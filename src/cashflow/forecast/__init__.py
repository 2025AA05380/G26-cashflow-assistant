"""M3 — Forecast engine (pure, deterministic; no LLM, no I/O).

Design choices
* Daily running balance, summarised into weeks. A daily balance (not a weekly
  one) is needed because a payment can push cash below the minimum mid-week
  even when the week closes healthy.
* Recurring rules are expanded into dated ``Occurrence`` objects first, so
  projection, affordability and diffs all share one source of truth.
* Monthly items keep their day-of-month; if a month is shorter (30th in Feb),
  the last day of that month is used.

Acceptance: reproduces ``tests/fixtures/expected_forecasts.json`` exactly.
Contract: implements ``cashflow.contracts.ForecastEngine``.
"""
from __future__ import annotations

import calendar
import datetime as dt
from typing import Optional

from cashflow.contracts import (AffordabilityResult, Direction, ForecastDiff, ForecastRequest,
                                ForecastResult, Occurrence, Recurrence, Transaction,
                                WeekDelta, WeekProjection)


def _monthly_dates(first: dt.date, last: dt.date) -> list[dt.date]:
    out, y, m = [], first.year, first.month
    while True:
        day = min(first.day, calendar.monthrange(y, m)[1])  # clamp 30/31 to month end
        d = dt.date(y, m, day)
        if d > last:
            return out
        out.append(d)
        m += 1
        if m == 13:
            y, m = y + 1, 1


class CashFlowForecastEngine:
    # ------------------------------------------------------------------ expand
    def expand(self, txs: list[Transaction], start: dt.date, end: dt.date) -> list[Occurrence]:
        """All cash movements between start and end (inclusive), sorted by date then tx_id."""
        out: list[Occurrence] = []
        for t in txs:
            last = min(end, t.end_date) if t.end_date else end
            if t.recurrence == Recurrence.NONE:
                dates = [t.date]
            elif t.recurrence == Recurrence.WEEKLY:
                dates, d = [], t.date
                while d <= last:
                    dates.append(d)
                    d += dt.timedelta(days=7)
            else:
                dates = _monthly_dates(t.date, last)
            sign = 1 if t.direction == Direction.INFLOW else -1
            label = t.counterparty or t.description or t.category.value
            out += [Occurrence(tx_id=t.tx_id, date=d, signed_amount_inr=sign * t.amount_inr, label=label)
                    for d in dates if start <= d <= last]
        return sorted(out, key=lambda o: (o.date, o.tx_id))

    # ----------------------------------------------------------------- helpers
    def _daily(self, txs, req: ForecastRequest, extra: Optional[tuple[dt.date, int]] = None):
        """Return {date: end-of-day balance} for every day in the horizon."""
        end = req.start_date + dt.timedelta(days=7 * req.horizon_weeks - 1)
        by_day: dict[dt.date, list[int]] = {}
        for o in self.expand(txs, req.start_date, end):
            by_day.setdefault(o.date, []).append(o.signed_amount_inr)
        if extra:
            by_day.setdefault(extra[0], []).append(-extra[1])
        bal, daily = req.opening_balance_inr, {}
        d = req.start_date
        while d <= end:
            bal += sum(by_day.get(d, []))
            daily[d] = bal
            d += dt.timedelta(days=1)
        return daily, by_day

    # ----------------------------------------------------------------- project
    def project(self, txs: list[Transaction], req: ForecastRequest,
                ledger_version: int = 0) -> ForecastResult:
        daily, by_day = self._daily(txs, req)
        weeks, opening = [], req.opening_balance_inr
        for w in range(req.horizon_weeks):
            ws = req.start_date + dt.timedelta(days=7 * w)
            days = [ws + dt.timedelta(days=i) for i in range(7)]
            moves = [a for d in days for a in by_day.get(d, [])]
            low_d = min(days, key=lambda d: (daily[d], d))
            closing = daily[days[-1]]
            weeks.append(WeekProjection(
                week_index=w + 1, week_start=ws, week_end=days[-1], opening_inr=opening,
                inflows_inr=sum(a for a in moves if a > 0),
                outflows_inr=-sum(a for a in moves if a < 0),
                closing_inr=closing, lowest_daily_inr=daily[low_d], lowest_daily_date=low_d,
                below_min=daily[low_d] < req.min_balance_inr))
            opening = closing
        breach = next((d for d in sorted(daily) if daily[d] < req.min_balance_inr), None)
        low = min(daily, key=lambda d: (daily[d], d))
        return ForecastResult(request=req, weeks=weeks, first_breach_date=breach,
                              lowest_balance_inr=daily[low], lowest_balance_date=low,
                              ledger_version=ledger_version)

    # -------------------------------------------------------------------- diff
    def diff(self, before: ForecastResult, after: ForecastResult,
             changed_tx_ids: list[str]) -> ForecastDiff:
        weeks = [WeekDelta(week_index=b.week_index, before_closing_inr=b.closing_inr,
                           after_closing_inr=a.closing_inr, delta_inr=a.closing_inr - b.closing_inr)
                 for b, a in zip(before.weeks, after.weeks) if a.closing_inr != b.closing_inr]
        return ForecastDiff(changed_tx_ids=changed_tx_ids, weeks=weeks,
                            breach_before=before.first_breach_date,
                            breach_after=after.first_breach_date)

    # ----------------------------------------------------------- affordability
    def affordability(self, txs: list[Transaction], req: ForecastRequest, on_date: dt.date,
                      extra_amount_inr: int = 0,
                      scheduled_tx_id: Optional[str] = None) -> AffordabilityResult:
        extra = (on_date, extra_amount_inr) if extra_amount_inr else None
        daily, _ = self._daily(txs, req, extra)
        prev = on_date - dt.timedelta(days=1)
        before = daily.get(prev, req.opening_balance_inr)
        after = daily[on_date]
        return AffordabilityResult(
            on_date=on_date, scheduled_tx_id=scheduled_tx_id, extra_amount_inr=extra_amount_inr,
            balance_before_inr=before, balance_after_inr=after, affordable=after >= 0,
            above_min=after >= req.min_balance_inr,
            shortfall_to_min_inr=max(0, req.min_balance_inr - after))
