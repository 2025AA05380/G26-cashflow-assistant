"""M2 — Dialogue manager (owner: Vinay).

How a turn works (``handle``):
  1. load the session (SQLite) -> 2. NLU parses the text -> 3. if a change is
  waiting for yes/no and the user starts something else, discard it ->
  4. dispatch on the intent -> 5. save the session -> 6. return a ResponsePlan.

Design choices
* A small explicit state machine (IDLE, COLLECTING_SLOTS, AWAITING_CONFIRMATION,
  CLARIFYING) instead of free-form LLM control: every turn is predictable and testable.
* Slot filling: each task lists its required slots; missing ones are asked for.
  The opening balance is never assumed.
* Never guess: if a name matches several entries, ask (CLARIFY).
* Safety for edits: updates and deletes show a before/after preview and need "yes".
  Adding a fully specified entry applies at once (nothing existing is overwritten).
* All numbers come from the forecast engine (M3); this module only decides WHAT to do.

Contract: implements ``cashflow.contracts.DialogueManager``.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional

from cashflow.contracts import (Category, DialogueStatus, Direction, Entities, ForecastRequest,
                                Intent, PendingAction, Recurrence, ResponseKind, ResponsePlan,
                                SessionState, Transaction, Turn)


def suggest_receivables(txs, affordability, horizon_end):
    """Deterministic suggestion rule for affordability replies (D1, UC5).

    Only when ``affordability.above_min`` is False: return at most ONE transaction,
    the largest one-off RECEIVABLE (inflow, recurrence none) dated after
    ``affordability.on_date`` and on or before ``horizon_end``. Ties: earlier date,
    then lower tx_id. Otherwise return [].
    """
    if affordability.above_min:
        return []
    pool = [t for t in txs if t.direction == Direction.INFLOW and t.category == Category.RECEIVABLE
            and t.recurrence == Recurrence.NONE and affordability.on_date < t.date <= horizon_end]
    pool.sort(key=lambda t: (-t.amount_inr, t.date, t.tx_id))
    return pool[:1]


ADD_REQUIRED = ["amount_inr", "date", "direction"]
NEW_VALUE_FIELDS = ("amount_inr", "date", "recurrence", "direction")


class CashFlowDialogueManager:
    def __init__(self, nlu, repo, engine, settings):
        self.nlu, self.repo, self.engine, self.settings = nlu, repo, engine, settings

    # =============================================================== helpers
    def _plan(self, kind, s: SessionState, **kw) -> ResponsePlan:
        return ResponsePlan(kind=kind, session=s, **kw)

    def _request(self, s: SessionState) -> Optional[ForecastRequest]:
        if s.opening_balance_inr is None:
            return None
        return ForecastRequest(start_date=self.settings.reference_date, horizon_weeks=s.horizon_weeks,
                               opening_balance_inr=s.opening_balance_inr, min_balance_inr=s.min_balance_inr)

    def _forecast(self, s, txs=None):
        req = self._request(s)
        if req is None:
            return None
        return self.engine.project(txs if txs is not None else self.repo.list_all(), req,
                                   self.repo.version())

    def _horizon_end(self, s) -> dt.date:
        return self.settings.reference_date + dt.timedelta(days=7 * s.horizon_weeks - 1)

    def _next_id(self) -> str:
        nums = [int(t.tx_id[1:]) for t in self.repo.list_all() if re.fullmatch(r"T\d+", t.tx_id)]
        return f"T{max(nums, default=0) + 1:03d}"

    def _ask(self, s, intent, collected, missing, target=None) -> ResponsePlan:
        s.status = DialogueStatus.COLLECTING_SLOTS
        s.pending = PendingAction(intent=intent, collected=collected, missing_slots=missing,
                                  target_tx_id=target)
        return self._plan(ResponseKind.ASK_SLOTS, s, missing_slots=missing)

    def _idle(self, s):
        s.status, s.pending = DialogueStatus.IDLE, None

    @staticmethod
    def _merge(base: Entities, new: Entities) -> Entities:
        return base.model_copy(update=new.model_dump(exclude_none=True))

    # ============================================================== main entry
    def handle(self, text: str, session_id: str) -> ResponsePlan:
        s = self.repo.load_session(session_id)
        r = self.nlu.parse(text, s)
        s.history.append(Turn(role="user", text=text))
        plan = self._dispatch(r, s)
        self.repo.save_session(plan.session)
        return plan

    def _dispatch(self, r, s) -> ResponsePlan:
        notes: list[str] = []
        # Off-script reply while a change awaits yes/no (rule in contracts.py)
        if s.status == DialogueStatus.AWAITING_CONFIRMATION and r.intent not in (
                Intent.CONFIRM, Intent.DENY, Intent.UPDATE_TRANSACTION, Intent.OUT_OF_SCOPE, Intent.HELP):
            notes.append(f"Note: discarded the pending change to {s.pending.target_tx_id}.")
            self._idle(s)

        if r.errors:  # invalid date / amount: report, keep what was valid, ask again
            ent = r.entities
            if r.intent == Intent.ADD_TRANSACTION:
                missing = [f for f in ADD_REQUIRED if getattr(ent, f) is None]
                s.status = DialogueStatus.COLLECTING_SLOTS
                s.pending = PendingAction(intent=r.intent, collected=ent, missing_slots=missing)
                return self._plan(ResponseKind.INVALID_INPUT, s, errors=r.errors, missing_slots=missing)
            return self._plan(ResponseKind.INVALID_INPUT, s, errors=r.errors)

        handler = {
            Intent.OUT_OF_SCOPE: lambda: self._plan(ResponseKind.OUT_OF_SCOPE, s),
            Intent.HELP: lambda: self._plan(ResponseKind.HELP, s),
            Intent.CONFIRM: lambda: self._confirm(s),
            Intent.DENY: lambda: self._deny(s),
            Intent.PROVIDE_INFO: lambda: self._provide_info(r.entities, s),
            Intent.SET_OPENING_BALANCE: lambda: self._set_opening(r.entities, s),
            Intent.SET_MIN_BALANCE: lambda: self._set_min(r.entities, s),
            Intent.SHOW_FORECAST: lambda: self._show_forecast(r.entities, s),
            Intent.QUERY_WEEK: lambda: self._query_week(r.entities, s),
            Intent.CHECK_AFFORDABILITY: lambda: self._affordability(r.entities, s),
            Intent.LIST_TRANSACTIONS: lambda: self._plan(ResponseKind.TRANSACTION_LIST, s,
                                                         candidates=self.repo.list_all()),
            Intent.UNDO: lambda: self._undo(s),
            Intent.RESET: lambda: self._reset(s),
            Intent.ADD_TRANSACTION: lambda: self._add(r.entities, s),
            Intent.UPDATE_TRANSACTION: lambda: self._change(Intent.UPDATE_TRANSACTION, r.entities, s),
            Intent.DELETE_TRANSACTION: lambda: self._change(Intent.DELETE_TRANSACTION, r.entities, s),
        }[r.intent]
        plan = handler()
        plan.errors = notes + plan.errors
        return plan

    # ======================================================== simple intents
    def _set_opening(self, e, s):
        if e.amount_inr is None:
            return self._ask(s, Intent.SET_OPENING_BALANCE, e, ["opening_balance_inr"])
        s.opening_balance_inr = e.amount_inr
        self._idle(s)
        return self._plan(ResponseKind.FORECAST, s, forecast=self._forecast(s))

    def _set_min(self, e, s):
        if e.amount_inr is None:
            return self._plan(ResponseKind.INVALID_INPUT, s, errors=["please give the minimum amount"])
        s.min_balance_inr = e.amount_inr
        return self._plan(ResponseKind.FORECAST if s.opening_balance_inr is not None else ResponseKind.INFO,
                          s, forecast=self._forecast(s), errors=[] if s.opening_balance_inr is not None
                          else [f"Minimum balance updated."])

    def _show_forecast(self, e, s):
        if e.horizon_weeks:
            s.horizon_weeks = e.horizon_weeks
        if e.amount_inr is not None:  # "forecast ... with an opening balance of 2.4 lakh" (E7)
            s.opening_balance_inr = e.amount_inr
        if s.opening_balance_inr is None:
            return self._ask(s, Intent.SHOW_FORECAST, e, ["opening_balance_inr"])
        self._idle(s)
        return self._plan(ResponseKind.FORECAST, s, forecast=self._forecast(s))

    def _query_week(self, e, s):
        if s.opening_balance_inr is None:
            return self._ask(s, Intent.QUERY_WEEK, e, ["opening_balance_inr"])
        f = self._forecast(s)
        idx = e.week_index or 1
        if idx > len(f.weeks):
            return self._plan(ResponseKind.INVALID_INPUT, s,
                              errors=[f"the forecast only covers {len(f.weeks)} weeks"])
        return self._plan(ResponseKind.WEEK_DETAIL, s, forecast=f, week_index=idx)

    def _affordability(self, e, s):
        if s.opening_balance_inr is None:
            return self._ask(s, Intent.CHECK_AFFORDABILITY, e, ["opening_balance_inr"])
        txs, req = self.repo.list_all(), self._request(s)
        end = self._horizon_end(s)
        sched = None
        if e.category or e.counterparty:
            for t in self.repo.find(counterparty=e.counterparty, category=e.category):
                dates = [o.date for o in self.engine.expand([t], req.start_date, end)]
                if dates and (e.date is None or e.date in dates):
                    sched, on_date = t, (e.date or dates[0])
                    break
        if sched is None and (e.date is None or e.amount_inr is None):
            return self._ask(s, Intent.CHECK_AFFORDABILITY, e,
                             [f for f in ("amount_inr", "date") if getattr(e, f) is None])
        if sched is None:
            on_date = e.date
        if not (req.start_date <= on_date <= end):
            return self._plan(ResponseKind.INVALID_INPUT, s, errors=["that date is outside the forecast"])
        extra = 0 if sched else e.amount_inr
        a = self.engine.affordability(txs, req, on_date, extra, sched.tx_id if sched else None)
        if sched:
            s.last_referenced_tx_id = sched.tx_id
        self._idle(s)
        return self._plan(ResponseKind.AFFORDABILITY, s, affordability=a,
                          suggestions=suggest_receivables(txs, a, end))

    def _undo(self, s):
        self.repo.undo()
        self._idle(s)
        return self._plan(ResponseKind.INFO, s, errors=["Undone: the last change was reverted."],
                          forecast=self._forecast(s))

    def _reset(self, s):
        self.repo.reset()
        fresh = SessionState(session_id=s.session_id)
        return self._plan(ResponseKind.INFO, fresh, errors=["Reset: demo data restored."])

    # ================================================================== add
    def _add(self, e, s):
        missing = [f for f in ADD_REQUIRED if getattr(e, f) is None]
        if missing:
            return self._ask(s, Intent.ADD_TRANSACTION, e, missing)
        if e.recurrence is None:
            return self._ask(s, Intent.ADD_TRANSACTION, e, ["recurrence"])
        before = self._forecast(s)
        tx = Transaction(tx_id=self._next_id(), direction=e.direction,
                         category=e.category or Category.OTHER, amount_inr=e.amount_inr, date=e.date,
                         recurrence=e.recurrence, counterparty=e.counterparty,
                         description=e.description or "")
        self.repo.add(tx)
        s.last_referenced_tx_id = tx.tx_id
        self._idle(s)
        after = self._forecast(s)
        diff = self.engine.diff(before, after, [tx.tx_id]) if before else None
        return self._plan(ResponseKind.CHANGE_APPLIED, s, transaction=tx, forecast=after, diff=diff)

    # ====================================================== update / delete
    def _resolve(self, e, s) -> tuple[Optional[Transaction], list[Transaction]]:
        """Return (single match, candidates). Never guesses between several matches."""
        if e.tx_id:
            t = self.repo.get(e.tx_id)
            return t, [] if t else []
        name = e.counterparty or e.description
        if name:
            matches = self.repo.find(counterparty=name)
            return (matches[0], []) if len(matches) == 1 else (None, matches)
        if s.status == DialogueStatus.AWAITING_CONFIRMATION and s.pending and s.pending.target_tx_id:
            return self.repo.get(s.pending.target_tx_id), []
        if s.last_referenced_tx_id:  # "make it ..." refers to the last item discussed
            return self.repo.get(s.last_referenced_tx_id), []
        return None, []

    def _change(self, intent, e, s):
        target, candidates = self._resolve(e, s)
        named = bool(e.tx_id or e.counterparty or e.description)
        if target is None and candidates:
            s.status = DialogueStatus.CLARIFYING
            s.pending = PendingAction(intent=intent, collected=e,
                                      candidates=[t.tx_id for t in candidates])
            return self._plan(ResponseKind.CLARIFY, s, candidates=candidates)
        if target is None and named:
            self._idle(s)
            return self._plan(ResponseKind.NOT_FOUND, s)
        if target is None:  # "make it monthly" with nothing referenced (E6)
            self._idle(s)
            return self._plan(ResponseKind.CLARIFY, s)
        return self._preview(intent, target, e, s)

    def _preview(self, intent, target, e, s):
        # Revising a change that is still waiting for yes/no (E8): build on the pending proposal.
        base = target
        if s.status == DialogueStatus.AWAITING_CONFIRMATION and s.pending and \
                s.pending.target_tx_id == target.tx_id and s.pending.proposed:
            base = s.pending.proposed
        current = self.repo.list_all()
        if intent == Intent.DELETE_TRANSACTION:
            proposed, new_list = None, [t for t in current if t.tx_id != target.tx_id]
        else:
            updates = {f: getattr(e, f) for f in NEW_VALUE_FIELDS if getattr(e, f) is not None}
            if not updates:
                return self._ask(s, intent, e, ["amount_inr", "date"], target=target.tx_id)
            proposed = base.model_copy(update=updates)
            Transaction.model_validate(proposed.model_dump())  # re-check contract rules
            new_list = [proposed if t.tx_id == target.tx_id else t for t in current]
        before, after = self._forecast(s, current), self._forecast(s, new_list)
        diff = self.engine.diff(before, after, [target.tx_id]) if before else None
        s.status = DialogueStatus.AWAITING_CONFIRMATION
        s.pending = PendingAction(intent=intent, collected=e, target_tx_id=target.tx_id,
                                  proposed=proposed, preview=diff)
        s.last_referenced_tx_id = target.tx_id
        return self._plan(ResponseKind.CONFIRM_CHANGE, s, transaction=proposed, diff=diff, forecast=after)

    def _confirm(self, s):
        p = s.pending
        if s.status != DialogueStatus.AWAITING_CONFIRMATION or p is None:
            return self._plan(ResponseKind.INFO, s, errors=["There is nothing waiting for confirmation."])
        before = self._forecast(s)
        if p.intent == Intent.DELETE_TRANSACTION:
            self.repo.delete(p.target_tx_id)
        else:
            self.repo.update(p.proposed)
        s.last_referenced_tx_id = p.target_tx_id
        self._idle(s)
        after = self._forecast(s)
        diff = self.engine.diff(before, after, [p.target_tx_id]) if before else None
        return self._plan(ResponseKind.CHANGE_APPLIED, s, transaction=p.proposed, forecast=after, diff=diff)

    def _deny(self, s):
        if s.status != DialogueStatus.AWAITING_CONFIRMATION:
            self._idle(s)
            return self._plan(ResponseKind.INFO, s, errors=["OK."])
        self._idle(s)
        return self._plan(ResponseKind.CHANGE_DISCARDED, s)

    # ========================================================= pending answers
    def _provide_info(self, e, s):
        p = s.pending
        if p is None or s.status == DialogueStatus.IDLE:
            return self._plan(ResponseKind.HELP, s)
        if s.status == DialogueStatus.CLARIFYING:
            cands = [self.repo.get(i) for i in p.candidates]
            pick = None
            if e.choice_index and e.choice_index <= len(cands):
                pick = cands[e.choice_index - 1]
            elif e.amount_inr is not None:
                pick = next((t for t in cands if t.amount_inr == e.amount_inr), None)
            elif e.description or e.counterparty:
                q = (e.description or e.counterparty).lower()
                pick = next((t for t in cands if q in t.description.lower()
                             or q in (t.counterparty or "").lower()), None)
            if pick is None:
                return self._plan(ResponseKind.CLARIFY, s, candidates=cands)
            # The selection answer is NOT a new value: continue with the original request.
            return self._preview(p.intent, pick, p.collected, self._as_idle(s))
        # COLLECTING_SLOTS: a bare amount fills the first missing amount-like slot
        if "opening_balance_inr" in p.missing_slots and e.amount_inr is not None:
            s.opening_balance_inr = e.amount_inr
            e = e.model_copy(update={"amount_inr": None})
        merged = self._merge(p.collected, e)
        rerun = {Intent.SHOW_FORECAST: self._show_forecast, Intent.QUERY_WEEK: self._query_week,
                 Intent.CHECK_AFFORDABILITY: self._affordability, Intent.ADD_TRANSACTION: self._add,
                 Intent.SET_OPENING_BALANCE: lambda m, st: self._set_opening(
                     m.model_copy(update={"amount_inr": st.opening_balance_inr}), st)}
        if p.intent in rerun:
            return rerun[p.intent](merged, s)
        target = self.repo.get(p.target_tx_id) if p.target_tx_id else None
        if target is None:
            return self._plan(ResponseKind.CLARIFY, s)
        return self._preview(p.intent, target, merged, self._as_idle(s))

    def _as_idle(self, s):
        self._idle(s)
        return s
