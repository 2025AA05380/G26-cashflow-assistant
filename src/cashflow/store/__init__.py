"""M3 — Persistence (SQLite).

Responsibilities
* Tables: transactions (current), ledger_versions (snapshot per change, for diff/undo),
  sessions (serialized ``SessionState``).
* ``init_db``: create schema and load ``data/seed_ledger.json`` IDEMPOTENTLY
  (safe to run on every pod start; never duplicates rows).
* ``reset``: restore the seeded ledger (each use case starts from the seed).

Contract: implements ``cashflow.contracts.LedgerRepository``.
Run: ``python -m cashflow.store.init_db``
"""


class SQLiteLedgerRepository:
    def __init__(self, db_path: str):
        self.db_path = db_path
        raise NotImplementedError("M3: implement SQLite repository")
