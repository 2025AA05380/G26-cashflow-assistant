"""M4 — Response generation and numeric-consistency guard.

Design choices
* Templates, one per ``ResponseKind``. Every number is formatted from a named
  field of the ``ResponsePlan``; nothing is computed here. This is why the
  assistant cannot "hallucinate" a balance.
* ``RupeeGuard`` re-reads the final text, extracts every rupee amount, and
  checks each against an allow-list built from the plan (by magnitude, so
  "drops by ₹12,000" matches a delta of -12,000). Scope: amounts only; see
  contracts.py.
* Optional LLM phrasing (Phase II): accepted only if the guard passes AND the
  amounts appear in the same order as in the template (compared by magnitude).

Contracts: ``ResponseGenerator`` and ``NumericGuard`` in cashflow.contracts.
"""
from __future__ import annotations

import datetime as dt
import re

from pydantic import BaseModel

from cashflow.contracts import BotReply, GuardResult, ResponseKind, ResponsePlan

_AMOUNT = re.compile(
    r"(?<![\w-])(?P<neg>[-−])?(?P<cur>₹|Rs\.?\s?|INR\s?)?(?P<neg2>[-−])?"
    r"(?P<num>\d[\d,]*(?:\.\d+)?)(?:\s*(?P<unit>lakhs?|lacs?|crores?|cr|k)\b)?", re.I)
_UNITS = {"k": 1_000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000,
          "crore": 10_000_000, "crores": 10_000_000, "cr": 10_000_000}


def extract_amounts(text: str) -> list[int]:
    """Return every rupee amount in ``text`` as int, in order of appearance.

    An amount is: a number marked with ₹ / Rs / INR; a comma-grouped number
    (2,51,500 or 251,500); a number with lakh / crore / k (1.2 lakh -> 120000);
    or any BARE number of 4+ digits that is not a plausible year (1900-2100).
    Negatives: -₹8,000, ₹-8,000 and the Unicode minus (−₹8,000) give -8000.
    Ignored: identifiers (INV-101, T004), years, day numbers and week numbers.
    """
    out = []
    for m in _AMOUNT.finditer(text):
        num = m.group("num").rstrip(",")
        unit = (m.group("unit") or "").lower()
        is_amount = bool(m.group("cur") or unit or "," in num)
        if not is_amount and "." not in num and len(num) >= 4:
            is_amount = not (1900 <= int(num) <= 2100)
        if not is_amount:
            continue
        value = int(round(float(num.replace(",", "")) * _UNITS.get(unit, 1)))
        out.append(-value if (m.group("neg") or m.group("neg2")) else value)
    return out


def _ints(obj, acc: set[int]) -> set[int]:
    """Collect every int (not bool) inside a Pydantic model, list or value."""
    if isinstance(obj, bool) or obj is None:
        return acc
    if isinstance(obj, int):
        acc.add(abs(obj))
    elif isinstance(obj, BaseModel):
        for name in type(obj).model_fields:
            if name != "history":
                _ints(getattr(obj, name), acc)
    elif isinstance(obj, (list, tuple)):
        for x in obj:
            _ints(x, acc)
    return acc


class RupeeGuard:
    def check(self, text: str, plan: ResponsePlan) -> GuardResult:
        allowed = _ints(plan, set())
        found = extract_amounts(text)
        unexpected = [n for n in found if abs(n) not in allowed]
        return GuardResult(passed=not unexpected, numbers_found=found, unexpected=unexpected)


# ------------------------------------------------------------------ formatting
def inr(n: int) -> str:
    """Indian grouping: 251500 -> ₹2,51,500; -8000 -> -₹8,000."""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"-₹{s}" if n < 0 else f"₹{s}"


def day(d: dt.date) -> str:
    return f"{d.day} {d.strftime('%b')} {d.year}"


SLOT_QUESTIONS = {
    "opening_balance_inr": "What is your current bank balance (opening balance)?",
    "amount_inr": "How much is it?", "date": "On what date?",
    "direction": "Is this money coming in or going out?",
    "recurrence": "Is it one-time, weekly or monthly?",
}


def _tx(t) -> str:
    who = t.counterparty or t.description or t.category.value
    rec = "" if t.recurrence.value == "none" else f", {t.recurrence.value}"
    sign = "in" if t.direction.value == "inflow" else "out"
    desc = f" ({t.description})" if t.description and t.description != who else ""
    return f"{who}{desc} {inr(t.amount_inr)} {sign} on {day(t.date)}{rec} [{t.tx_id}]"


def _forecast_lines(f) -> list[str]:
    lines = [f"Week {w.week_index} ({w.week_start.day} {w.week_start.strftime('%b')}–"
             f"{w.week_end.day} {w.week_end.strftime('%b')}): in {inr(w.inflows_inr)}, "
             f"out {inr(w.outflows_inr)}, closes {inr(w.closing_inr)}"
             + ("  ⚠ below minimum" if w.below_min else "") for w in f.weeks]
    if f.first_breach_date:
        lines.append(f"Alert: cash first drops below your {inr(f.request.min_balance_inr)} minimum on "
                     f"{day(f.first_breach_date)}. Lowest point: {inr(f.lowest_balance_inr)} on "
                     f"{day(f.lowest_balance_date)}.")
    else:
        lines.append(f"Cash stays above your {inr(f.request.min_balance_inr)} minimum. Lowest point: "
                     f"{inr(f.lowest_balance_inr)} on {day(f.lowest_balance_date)}.")
    if f.lowest_balance_inr < 0:
        lines.append("Warning: cash goes negative in this period.")
    return lines


NEED_BALANCE = ("I can't show the effect on the forecast yet, because I don't know your opening "
                "balance. Please tell me your current bank balance first.")


def _diff_lines(d) -> list[str]:
    if d is None:  # no forecast possible: opening balance not given yet
        return [NEED_BALANCE]
    if not d.weeks:
        return ["No weekly closing balance changes."]
    return [f"Week {w.week_index}: {inr(w.before_closing_inr)} → {inr(w.after_closing_inr)} "
            f"({'+' if w.delta_inr > 0 else '-'}{inr(abs(w.delta_inr))})" for w in d.weeks]


class TemplateResponder:
    def __init__(self, guard=None):
        self.guard = guard or RupeeGuard()

    def text(self, p: ResponsePlan) -> str:  # noqa: C901 - one branch per kind is clearest
        k = p.kind
        notes = [e for e in p.errors if e.startswith("Note:")]
        errs = [e for e in p.errors if not e.startswith("Note:")]
        out: list[str] = notes[:]
        if k == ResponseKind.ASK_SLOTS:
            out.append(" ".join(SLOT_QUESTIONS.get(s, f"Please give the {s}.") for s in p.missing_slots))
        elif k == ResponseKind.INVALID_INPUT:
            out.append("I couldn't use that: " + "; ".join(errs) + ".")
            if p.missing_slots:
                out.append(" ".join(SLOT_QUESTIONS.get(s, s) for s in p.missing_slots))
        elif k == ResponseKind.CLARIFY:
            if p.candidates:
                out.append("More than one entry matches. Which one do you mean?")
                out += [f"{i}. {_tx(t)}" for i, t in enumerate(p.candidates, 1)]
            else:
                out.append("Which transaction do you mean? Please name it (for example, "
                           "'the Hotel Lumbini payment').")
        elif k == ResponseKind.CONFIRM_CHANGE:
            verb = "Delete" if p.transaction is None else "Change to"
            out.append(f"{verb}: {_tx(p.transaction)}" if p.transaction else "Delete this entry?")
            out.append("Effect on the forecast:")
            out += _diff_lines(p.diff)
            out.append("Apply this change? (yes / no)")
        elif k == ResponseKind.CHANGE_APPLIED:
            out.append("Done." + (f" Saved: {_tx(p.transaction)}." if p.transaction else ""))
            out += _diff_lines(p.diff)
            if p.forecast:
                out += _forecast_lines(p.forecast)[-2:] if p.forecast.lowest_balance_inr < 0 \
                    else _forecast_lines(p.forecast)[-1:]
        elif k == ResponseKind.CHANGE_DISCARDED:
            out.append("OK, no change made. What would you like to change instead?")
        elif k == ResponseKind.FORECAST and p.forecast:
            out.append(f"{p.forecast.request.horizon_weeks}-week forecast from "
                       f"{day(p.forecast.request.start_date)} "
                       f"(opening {inr(p.forecast.request.opening_balance_inr)}):")
            out += _forecast_lines(p.forecast)
        elif k == ResponseKind.WEEK_DETAIL and p.forecast and p.week_index:
            w = p.forecast.weeks[p.week_index - 1]
            out.append(f"Week {w.week_index} ({day(w.week_start)} – {day(w.week_end)}): opens "
                       f"{inr(w.opening_inr)}, in {inr(w.inflows_inr)}, out {inr(w.outflows_inr)}, "
                       f"closes {inr(w.closing_inr)}. Lowest {inr(w.lowest_daily_inr)} on "
                       f"{day(w.lowest_daily_date)}" + (" (below your minimum)." if w.below_min else "."))
        elif k == ResponseKind.AFFORDABILITY and p.affordability:
            a = p.affordability
            if not a.affordable:
                out.append(f"No. Your balance would go from {inr(a.balance_before_inr)} to "
                           f"{inr(a.balance_after_inr)} on {day(a.on_date)}.")
            elif a.above_min:
                out.append(f"Yes. Your balance goes from {inr(a.balance_before_inr)} to "
                           f"{inr(a.balance_after_inr)} on {day(a.on_date)}, above your minimum.")
            else:
                out.append(f"Yes. Your balance goes from {inr(a.balance_before_inr)} to "
                           f"{inr(a.balance_after_inr)} on {day(a.on_date)}, which is "
                           f"{inr(a.shortfall_to_min_inr)} below your {inr(p.session.min_balance_inr)} buffer.")
            for t in p.suggestions:
                out.append(f"Suggestion: {t.counterparty or t.description} owes {inr(t.amount_inr)} due "
                           f"{day(t.date)}; asking them to pay earlier would help.")
        elif k == ResponseKind.TRANSACTION_LIST:
            out.append("Your scheduled transactions:")
            out += [f"- {_tx(t)}" for t in p.candidates]
        elif k == ResponseKind.NOT_FOUND:
            out.append("I couldn't find that transaction. Say 'list transactions' to see them all.")
        elif k == ResponseKind.OUT_OF_SCOPE:
            out.append("I can only help with your business cash-flow forecast: adding, changing or "
                       "removing payments, and checking balances.")
        elif k == ResponseKind.HELP:
            out.append("Try: 'Forecast the next 8 weeks', 'Add rent of 40k on the 5th every month', "
                       "'Move the Sharma invoice to 22 December', 'Can I pay salaries on the 30th?'.")
        else:  # INFO and anything else
            out += errs or ["OK."]
            if p.forecast:
                out += _forecast_lines(p.forecast)[-1:]
        return "\n".join(out)

    def render(self, plan: ResponsePlan) -> BotReply:
        text = self.text(plan)
        g = self.guard.check(text, plan)
        return BotReply(text=text, plan=plan, numbers_in_text=g.numbers_found, guard_passed=g.passed)
