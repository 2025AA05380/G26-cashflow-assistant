"""M2 unit tests: state-machine behaviour not covered by the scenarios."""
import pytest

from cashflow.app import build_app
from cashflow.contracts import DialogueStatus
from conftest import call_or_skip


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODE", "rules")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "d.db"))
    a = call_or_skip(build_app)  # skips until M1, M3 and M4 are merged
    a.repo.reset()
    s = a.repo.load_session("u")
    s.opening_balance_inr = 240000
    a.repo.save_session(s)
    return a


def test_new_task_during_confirmation_discards_pending(app):
    call_or_skip(app.dialogue.handle, "help", "u")
    app.dialogue.handle("Hotel Lumbini will pay on 4 Jan, not 8 Jan", "u")
    v = app.repo.version()
    plan = app.dialogue.handle("Forecast the next 8 weeks", "u")
    assert plan.kind.value == "forecast" and app.repo.version() == v
    assert any("discarded" in e for e in plan.errors)
    assert app.repo.load_session("u").status == DialogueStatus.IDLE


def test_undo_reverts_last_change(app):
    app.dialogue.handle("Hotel Lumbini will pay on 4 Jan, not 8 Jan", "u")
    app.dialogue.handle("yes", "u")
    assert app.repo.get("T004").date.day == 4
    app.dialogue.handle("undo", "u")
    assert app.repo.get("T004").date.day == 8


def test_session_survives_new_app_instance(app, monkeypatch):
    app.dialogue.handle("Add a payment to Packwell Packaging", "u")
    again = build_app()  # same DB path: simulates a restart
    assert again.repo.load_session("u").status == DialogueStatus.COLLECTING_SLOTS
