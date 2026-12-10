"""
Synthetic ledger for the demo business "Chai & Crumbs Bakery" (fictional).

Shared foundation file (authored by M2); changes via PR. All data is invented; no real people, accounts or credentials.

The ledger is hand-specified rather than randomly generated, so every
expected number in the use cases is fixed and reviewable. It deliberately
includes TWO "Sharma Caterers" receivables, so ambiguous references
("move the Sharma invoice") must trigger a clarification.

Usage:
    python data/seed.py            # writes data/seed_ledger.json
    python data/seed.py --check    # validates against contracts, prints summary
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cashflow.contracts import (DEFAULT_HORIZON_WEEKS, DEFAULT_MIN_BALANCE_INR,  # noqa: E402
                                Category, Direction, Recurrence, Transaction)

DEMO_OPENING_BALANCE_INR = 240_000   # what the user states in Use Case 1
DEMO_MIN_BALANCE_INR = DEFAULT_MIN_BALANCE_INR
DEMO_REFERENCE_DATE = date(2026, 12, 1)
DEMO_HORIZON_WEEKS = DEFAULT_HORIZON_WEEKS


def seed_transactions() -> list[Transaction]:
    I, O = Direction.INFLOW, Direction.OUTFLOW
    W, M, N = Recurrence.WEEKLY, Recurrence.MONTHLY, Recurrence.NONE
    return [
        # ---------------- inflows ----------------
        Transaction(tx_id="T001", direction=I, category=Category.SALES, amount_inr=55_000,
                    date=date(2026, 12, 4), recurrence=W, counterparty=None,
                    description="Weekly counter sales"),
        Transaction(tx_id="T002", direction=I, category=Category.RECEIVABLE, amount_inr=50_000,
                    date=date(2026, 12, 15), recurrence=N, counterparty="Sharma Caterers",
                    description="Invoice INV-101"),
        Transaction(tx_id="T003", direction=I, category=Category.RECEIVABLE, amount_inr=35_000,
                    date=date(2027, 1, 10), recurrence=N, counterparty="Sharma Caterers",
                    description="Invoice INV-114"),
        Transaction(tx_id="T004", direction=I, category=Category.RECEIVABLE, amount_inr=120_000,
                    date=date(2027, 1, 8), recurrence=N, counterparty="Hotel Lumbini Grand",
                    description="Wedding order INV-108"),
        Transaction(tx_id="T005", direction=I, category=Category.SALES, amount_inr=45_000,
                    date=date(2026, 12, 20), recurrence=M, counterparty="Techpark Canteen",
                    description="Monthly canteen supply contract"),
        # ---------------- outflows ----------------
        Transaction(tx_id="T006", direction=O, category=Category.RENT, amount_inr=40_000,
                    date=date(2026, 12, 5), recurrence=M, counterparty="Landlord",
                    description="Shop rent"),
        Transaction(tx_id="T007", direction=O, category=Category.SALARY, amount_inr=210_000,
                    date=date(2026, 12, 30), recurrence=M, counterparty=None,
                    description="Staff salaries"),
        Transaction(tx_id="T008", direction=O, category=Category.SUPPLIER, amount_inr=30_000,
                    date=date(2026, 12, 7), recurrence=W, counterparty="Sri Lakshmi Flour Mills",
                    description="Weekly flour and dairy"),
        Transaction(tx_id="T009", direction=O, category=Category.UTILITIES, amount_inr=18_000,
                    date=date(2026, 12, 10), recurrence=M, counterparty="Electricity board",
                    description="Electricity bill"),
        Transaction(tx_id="T010", direction=O, category=Category.LOAN_EMI, amount_inr=22_500,
                    date=date(2026, 12, 7), recurrence=M, counterparty="Bank",
                    description="Oven loan EMI"),
        Transaction(tx_id="T011", direction=O, category=Category.TAX, amount_inr=38_000,
                    date=date(2026, 12, 20), recurrence=M, counterparty="GST",
                    description="Monthly GST payment"),
        Transaction(tx_id="T012", direction=O, category=Category.EQUIPMENT, amount_inr=65_000,
                    date=date(2026, 12, 12), recurrence=N, counterparty="Deccan Ovens Service",
                    description="Oven repair"),
    ]


def write_json(path: Path = ROOT / "data" / "seed_ledger.json") -> Path:
    payload = {
        "business": "Chai & Crumbs Bakery (fictional)",
        "reference_date": DEMO_REFERENCE_DATE.isoformat(),
        "opening_balance_inr": DEMO_OPENING_BALANCE_INR,
        "min_balance_inr": DEMO_MIN_BALANCE_INR,
        "horizon_weeks": DEMO_HORIZON_WEEKS,
        "transactions": [t.model_dump(mode="json") for t in seed_transactions()],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    txs = seed_transactions()
    ids = [t.tx_id for t in txs]
    assert len(ids) == len(set(ids)), "duplicate tx_id"
    if "--check" in sys.argv:
        print(f"{len(txs)} transactions valid; "
              f"{sum(t.direction == Direction.INFLOW for t in txs)} inflows, "
              f"{sum(t.direction == Direction.OUTFLOW for t in txs)} outflows")
    else:
        print(f"wrote {write_json()}")
