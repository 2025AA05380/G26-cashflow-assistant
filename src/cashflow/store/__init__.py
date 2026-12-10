"""M3 — Persistence (SQLite).

Design choices
* Every change stores a FULL ledger snapshot as a new version. With ~20
  transactions this is tiny, and it makes undo, diffs and the
  "ledger unchanged" test trivial and reliable.
* Sessions are stored as JSON of ``SessionState`` so dialogue context
  survives restarts (multi-turn state persistence).
* ``init_db`` is idempotent: it seeds only an empty database, so it is safe
  to run on every Prayogshala pod start.

Contract: implements ``cashflow.contracts.LedgerRepository``.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Optional

from cashflow.config import REPO_ROOT
from cashflow.contracts import Category, SessionState, Transaction

SEED_JSON = REPO_ROOT / "data" / "seed_ledger.json"
SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger_versions (version INTEGER PRIMARY KEY, snapshot TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (session_id TEXT PRIMARY KEY, state TEXT NOT NULL);
"""


def load_seed() -> list[Transaction]:
    data = json.loads(SEED_JSON.read_text(encoding="utf-8"))
    return [Transaction.model_validate(t) for t in data["transactions"]]


class SQLiteLedgerRepository:
    def __init__(self, db_path: str):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)
        if self.version() == 0:  # idempotent seeding
            self._write_version(1, load_seed())

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    # -------------------------------------------------------------- versions
    def version(self) -> int:
        with self._conn() as c:
            return c.execute("SELECT COALESCE(MAX(version), 0) FROM ledger_versions").fetchone()[0]

    def _write_version(self, v: int, txs: list[Transaction]) -> int:
        snap = json.dumps([t.model_dump(mode="json") for t in txs])
        with self._conn() as c:
            c.execute("INSERT INTO ledger_versions(version, snapshot) VALUES (?, ?)", (v, snap))
        return v

    def _commit(self, txs: list[Transaction]) -> int:
        return self._write_version(self.version() + 1, txs)

    def list_all(self) -> list[Transaction]:
        with self._conn() as c:
            row = c.execute("SELECT snapshot FROM ledger_versions ORDER BY version DESC LIMIT 1").fetchone()
        txs = [Transaction.model_validate(t) for t in json.loads(row[0])] if row else []
        return sorted(txs, key=lambda t: (t.date, t.tx_id))

    # ------------------------------------------------------------- mutations
    def add(self, tx: Transaction) -> int:
        txs = self.list_all()
        if any(t.tx_id == tx.tx_id for t in txs):
            raise ValueError(f"duplicate tx_id {tx.tx_id}")
        return self._commit(txs + [tx])

    def update(self, tx: Transaction) -> int:
        txs = self.list_all()
        if not any(t.tx_id == tx.tx_id for t in txs):
            raise KeyError(tx.tx_id)
        return self._commit([tx if t.tx_id == tx.tx_id else t for t in txs])

    def delete(self, tx_id: str) -> int:
        txs = self.list_all()
        if not any(t.tx_id == tx_id for t in txs):
            raise KeyError(tx_id)
        return self._commit([t for t in txs if t.tx_id != tx_id])

    def undo(self) -> int:
        """Drop the latest version (never the seeded version 1)."""
        v = self.version()
        if v > 1:
            with self._conn() as c:
                c.execute("DELETE FROM ledger_versions WHERE version = ?", (v,))
        return self.version()

    def reset(self) -> int:
        with self._conn() as c:
            c.execute("DELETE FROM ledger_versions")
            c.execute("DELETE FROM sessions")
        return self._write_version(1, load_seed())

    # ---------------------------------------------------------------- queries
    def get(self, tx_id: str) -> Optional[Transaction]:
        return next((t for t in self.list_all() if t.tx_id == tx_id), None)

    def find(self, counterparty: Optional[str] = None,
             category: Optional[Category] = None) -> list[Transaction]:
        """Case-insensitive substring on counterparty OR description; filters AND together."""
        q = (counterparty or "").strip().lower()
        out = []
        for t in self.list_all():
            if q and q not in (t.counterparty or "").lower() and q not in t.description.lower():
                continue
            if category and t.category != category:
                continue
            out.append(t)
        return out  # list_all is already sorted by date, then tx_id

    # --------------------------------------------------------------- sessions
    def load_session(self, session_id: str) -> SessionState:
        with self._conn() as c:
            row = c.execute("SELECT state FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
        return SessionState.model_validate_json(row[0]) if row else SessionState(session_id=session_id)

    def save_session(self, session: SessionState) -> None:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO sessions(session_id, state) VALUES (?, ?)",
                      (session.session_id, session.model_dump_json()))
