"""End-to-end checks of the five use cases and edge cases (rules mode).
Skips until the whole pipeline is implemented; owned by M4's harness."""
import json
from pathlib import Path

import pytest

from conftest import call_or_skip

CASES = json.loads((Path(__file__).parent / "use_cases.json").read_text())
ALL = CASES["use_cases"] + CASES["edge_cases"]


KNOWN_KEYS = {
    "kind", "missing_slots_include", "candidates", "target_tx_id", "diff_weeks", "week_closings",
    "first_breach_date", "lowest_balance_inr", "lowest_balance_date", "week_index", "week_closing",
    "week_lowest", "week_lowest_date", "suggestions", "scheduled_tx_id", "balance_before_inr",
    "balance_after_inr", "affordable", "above_min", "shortfall_to_min_inr", "ledger_unchanged",
}


def test_expectation_keys_are_all_known():
    """An unknown key would be silently ignored and the test would pass when it should not."""
    for case in ALL:
        for turn in case["turns"]:
            unknown = set(turn["expect"]) - KNOWN_KEYS
            assert not unknown, f'{case["id"]}: unknown expect keys {unknown}'


def _check(plan, exp, version_before, repo):
    assert plan.kind.value == exp["kind"]
    if "missing_slots_include" in exp:
        assert set(exp["missing_slots_include"]) <= set(plan.missing_slots)
    if "candidates" in exp:
        assert sorted(t.tx_id for t in plan.candidates) == exp["candidates"]
    if "target_tx_id" in exp:
        assert plan.session.pending and plan.session.pending.target_tx_id == exp["target_tx_id"]
    if "diff_weeks" in exp:
        got = {str(w.week_index): w.delta_inr for w in plan.diff.weeks}
        assert got == exp["diff_weeks"]
    if "week_closings" in exp:
        assert [w.closing_inr for w in plan.forecast.weeks] == exp["week_closings"]
    for key in ("first_breach_date", "lowest_balance_inr", "lowest_balance_date"):
        if key in exp:
            assert str(getattr(plan.forecast, key)) == str(exp[key])
    if "week_index" in exp:
        w = plan.forecast.weeks[exp["week_index"] - 1]
        assert (w.closing_inr, w.lowest_daily_inr, str(w.lowest_daily_date)) == \
               (exp["week_closing"], exp["week_lowest"], exp["week_lowest_date"])
    if "suggestions" in exp:
        assert [t.tx_id for t in plan.suggestions] == exp["suggestions"]
    for key in ("scheduled_tx_id", "balance_before_inr", "balance_after_inr", "affordable",
                "above_min", "shortfall_to_min_inr"):
        if key in exp:
            assert getattr(plan.affordability, key) == exp[key]
    if exp.get("ledger_unchanged"):
        assert repo.version() == version_before


@pytest.mark.parametrize("case", ALL, ids=[c["id"] for c in ALL])
def test_case(case, tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODE", "rules")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    from cashflow.app import build_app
    app = call_or_skip(build_app)
    repo = app.repo
    call_or_skip(repo.reset)
    session_id = case["id"]
    if case["preconditions"]:
        s = repo.load_session(session_id)
        s.opening_balance_inr = case["preconditions"]["opening_balance_inr"]
        repo.save_session(s)
    for turn in case["turns"]:
        before = repo.version()
        plan = call_or_skip(app.dialogue.handle, turn["user"], session_id)
        _check(plan, turn["expect"], before, repo)
        # Every reply must pass the guard. Run it HERE, independently of the responder,
        # so a responder that skips the guard cannot pass by default.
        reply = call_or_skip(app.responder.render, plan)
        result = call_or_skip(app.guard.check, reply.text, plan)
        assert result.passed, f"guard rejected {result.unexpected}: {reply.text!r}"
        assert reply.guard_passed, "responder did not record a passing guard check"


def test_chat_equals_handle_plus_render(tmp_path, monkeypatch):
    """ChatApp.chat must be exactly dialogue.handle followed by responder.render."""
    monkeypatch.setenv("LLM_MODE", "rules")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "c.db"))
    from cashflow.app import build_app
    app = call_or_skip(build_app)
    call_or_skip(app.repo.reset)
    for sid in ("via_chat", "via_parts"):
        s = app.repo.load_session(sid)
        s.opening_balance_inr = 240000
        app.repo.save_session(s)
    text = "Can I pay salaries on the 30th?"
    a = call_or_skip(app.chat, text, "via_chat")
    b = app.responder.render(app.dialogue.handle(text, "via_parts"))
    assert a.text == b.text and a.guard_passed and b.guard_passed
