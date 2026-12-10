"""M2 — Dialogue manager (owner: Vinay).

Responsibilities
* State machine over ``DialogueStatus``: IDLE -> COLLECTING_SLOTS ->
  AWAITING_CONFIRMATION -> IDLE, plus CLARIFYING for ambiguous references.
* Required slots per intent (ADD: amount, date, direction; recurrence asked if absent).
* Opening balance is a required slot; never assume zero.
* Reference resolution: "it"/"that" -> ``session.last_referenced_tx_id``;
  >1 ledger match -> CLARIFY with candidates (never guess).
* Policy: complete ADD applies immediately; UPDATE/DELETE show a preview diff and
  require CONFIRM. DENY discards the pending change, ledger unchanged.
* Orchestration: NLU -> state -> repository / forecast engine -> ResponsePlan.

Contract: implements ``cashflow.contracts.DialogueManager``.
"""
from cashflow.contracts import ResponsePlan


def suggest_receivables(txs, affordability, horizon_end):
    """Deterministic suggestion rule for affordability replies (D1, UC5).

    Only when ``affordability.above_min`` is False: return at most ONE transaction,
    the largest one-off RECEIVABLE (direction inflow, recurrence none) dated after
    ``affordability.on_date`` and on or before ``horizon_end``. Ties: earlier date,
    then lower tx_id. Otherwise return [].
    """
    raise NotImplementedError("M2: implement suggestion rule")


class CashFlowDialogueManager:
    def __init__(self, nlu, repo, engine, settings):
        self.nlu, self.repo, self.engine, self.settings = nlu, repo, engine, settings

    def handle(self, text: str, session_id: str) -> ResponsePlan:
        raise NotImplementedError("M2: implement dialogue manager")
