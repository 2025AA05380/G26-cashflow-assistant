"""M3 — Forecast engine (pure, deterministic; no LLM).

Responsibilities
* ``expand``: recurring rules -> dated ``Occurrence`` list (monthly clamps to month end;
  weekly steps 7 days; respects ``end_date``).
* ``project``: daily running balance from ``req.start_date``; weekly buckets;
  ``lowest_daily_inr`` and ``below_min`` per week; first breach date.
* ``diff``: per-week closing deltas between two forecasts.
* ``affordability``: balance before/after a scheduled or hypothetical payment.

Acceptance: must reproduce ``tests/fixtures/expected_forecasts.json`` exactly.
Contract: implements ``cashflow.contracts.ForecastEngine``.
"""


class CashFlowForecastEngine:
    def expand(self, txs, start, end):
        raise NotImplementedError("M3: implement expand")

    def project(self, txs, req, ledger_version=0):
        raise NotImplementedError("M3: implement project")

    def diff(self, before, after, changed_tx_ids):
        raise NotImplementedError("M3: implement diff")

    def affordability(self, txs, req, on_date, extra_amount_inr=0, scheduled_tx_id=None):
        raise NotImplementedError("M3: implement affordability")
