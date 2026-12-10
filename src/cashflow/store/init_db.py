"""python -m cashflow.store.init_db  — create the SQLite DB and seed it once (idempotent)."""
from cashflow.config import Settings
from cashflow.store import SQLiteLedgerRepository

if __name__ == "__main__":
    s = Settings.from_env()
    repo = SQLiteLedgerRepository(s.db_path)
    print(f"DB ready at {s.db_path}: ledger version {repo.version()}, "
          f"{len(repo.list_all())} transactions")
