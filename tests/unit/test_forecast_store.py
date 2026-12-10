"""M3 unit tests: recurrence edge cases and repository behaviour."""
import datetime as dt

from cashflow.contracts import Category, Direction, Recurrence, Transaction
from cashflow.forecast import CashFlowForecastEngine
from cashflow.store import SQLiteLedgerRepository


def _tx(**kw):
    base = dict(tx_id="X1", direction=Direction.OUTFLOW, category=Category.RENT, amount_inr=1000,
                date=dt.date(2027, 1, 31), recurrence=Recurrence.MONTHLY)
    base.update(kw)
    return Transaction(**base)


def test_monthly_31st_clamps_to_end_of_february():
    occ = CashFlowForecastEngine().expand([_tx()], dt.date(2027, 1, 1), dt.date(2027, 3, 31))
    assert [o.date for o in occ] == [dt.date(2027, 1, 31), dt.date(2027, 2, 28), dt.date(2027, 3, 31)]


def test_end_date_stops_recurrence():
    occ = CashFlowForecastEngine().expand([_tx(end_date=dt.date(2027, 2, 28))],
                                          dt.date(2027, 1, 1), dt.date(2027, 6, 30))
    assert len(occ) == 2


def test_init_is_idempotent(tmp_path):
    p = str(tmp_path / "s.db")
    SQLiteLedgerRepository(p)
    repo = SQLiteLedgerRepository(p)  # second start must not reseed
    assert repo.version() == 1 and len(repo.list_all()) == 12


def test_undo_never_removes_seed(tmp_path):
    repo = SQLiteLedgerRepository(str(tmp_path / "u.db"))
    assert repo.undo() == 1 and len(repo.list_all()) == 12
