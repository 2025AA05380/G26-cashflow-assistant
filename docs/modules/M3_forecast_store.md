# M3 — Forecast engine and SQLite store

**Your files:** `src/cashflow/forecast/__init__.py`, `src/cashflow/store/__init__.py`, `src/cashflow/store/init_db.py`, `tests/unit/test_forecast_store.py`

**What it does (say this in the video):** It turns the ledger into a day-by-day bank balance for 8 weeks, summarises it per week, flags days below the minimum, compares two forecasts (diff), and answers "can I pay X on date D". The store saves every ledger change as a new version in SQLite (for undo and diffs) and saves each conversation's state.

**Design decision to explain:** a *daily* balance, not weekly. Salaries on 30 Dec push cash to ₹41,500 (below the ₹50,000 minimum) even though week 6 closes healthy, and a weekly-only view would hide that.

**Challenge you resolved:** a monthly payment on the 31st has no 31 Feb. Fix: clamp to the last day of the month (`_monthly_dates`). Test: `test_monthly_31st_clamps_to_end_of_february`.

**Run in the video:**
```
python -m pytest -q tests/unit/test_forecast_store.py tests/contract/test_module_contracts.py -k "m3 or forecast or store"
python -m cashflow.store.init_db   (with PYTHONPATH=src; Windows: $env:PYTHONPATH="src")
```
**AI_USAGE.md row to add:** `| <date> | <your name> (M3) | Claude (claude.ai) | Forecast engine and SQLite store code and unit tests | Reviewed, ran tests, can explain each function |`
