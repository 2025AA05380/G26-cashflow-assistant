"""Contract tests that must pass from day one (no module code needed)."""
from datetime import date

import pytest
from pydantic import ValidationError

from cashflow.config import Settings
from cashflow.contracts import (Category, Direction, Entities, NLUResult, Recurrence,
                                SessionState, Transaction)
from seed import DEMO_OPENING_BALANCE_INR, seed_transactions


def test_seed_is_valid_and_ids_unique():
    txs = seed_transactions()
    assert len(txs) == 12
    assert len({t.tx_id for t in txs}) == 12


def test_seed_has_two_sharma_receivables_for_clarification():
    sharma = [t for t in seed_transactions() if t.counterparty == "Sharma Caterers"]
    assert sorted(t.tx_id for t in sharma) == ["T002", "T003"]


def test_money_is_positive_int():
    with pytest.raises(ValidationError):
        Transaction(tx_id="X", direction=Direction.OUTFLOW, category=Category.RENT,
                    amount_inr=-5000, date=date(2026, 12, 5))


def test_end_date_cannot_precede_start():
    with pytest.raises(ValidationError):
        Transaction(tx_id="X", direction=Direction.OUTFLOW, category=Category.RENT,
                    amount_inr=5000, date=date(2026, 12, 5), recurrence=Recurrence.MONTHLY,
                    end_date=date(2026, 11, 1))


def test_entities_reject_unknown_fields():
    with pytest.raises(ValidationError):
        Entities(amount=5000)  # must be amount_inr


def test_nlu_result_json_roundtrip():
    r = NLUResult(intent="add_transaction", entities=Entities(amount_inr=12000),
                  confidence=0.9, source="rules", raw_text="12k")
    assert NLUResult.model_validate_json(r.model_dump_json()) == r


def test_opening_balance_has_no_default():
    assert SessionState(session_id="s").opening_balance_inr is None


def test_settings_defaults_are_deterministic(monkeypatch):
    for k in ("LLM_MODE", "REFERENCE_DATE", "LLM_TEMPERATURE"):
        monkeypatch.delenv(k, raising=False)
    s = Settings.from_env()
    assert (s.llm_mode, s.reference_date, s.llm_temperature) == ("rules", date(2026, 12, 1), 0.0)


def test_demo_opening_balance_matches_fixture(expected):
    assert expected["request"]["opening_balance_inr"] == DEMO_OPENING_BALANCE_INR


# Regression: a field named `date` must not shadow the `date` type (see contracts.py import note).
def test_entities_date_parses_iso_string():
    assert Entities(date="2026-12-20").date == date(2026, 12, 20)


def test_entities_impossible_date_fails_cleanly():
    with pytest.raises(ValidationError):
        Entities(date="2026-02-31")


def test_entities_negative_amount_fails_cleanly():
    # M1 must catch this ValidationError and report it in NLUResult.errors, not crash.
    with pytest.raises(ValidationError):
        Entities(amount_inr=-5000)


def _all_models():
    from cashflow import contracts
    for name in dir(contracts):
        cls = getattr(contracts, name)
        if isinstance(cls, type) and issubclass(cls, contracts.BaseModel) and cls is not contracts.BaseModel:
            yield name, cls


def test_no_field_is_silently_none_only():
    """Catches the shadowing bug for ANY field name (e.g. a future `due_on`):
    a shadowed annotation collapses to NoneType."""
    for name, cls in _all_models():
        for fname, f in cls.model_fields.items():
            assert f.annotation is not type(None), f"{name}.{fname} resolved to NoneType"


def test_every_date_like_field_is_typed_as_date():
    import datetime as dt
    import typing
    for name, cls in _all_models():
        for fname, f in cls.model_fields.items():
            if (fname == "date" or fname.endswith("_date") or fname.startswith("date_")
                    or fname in ("week_start", "week_end") or fname.endswith("_on")):
                args = typing.get_args(f.annotation) or (f.annotation,)
                assert dt.date in args, f"{name}.{fname} is {f.annotation}"


@pytest.mark.parametrize("bad", ["5000", 12.5, 12.0, True])
def test_money_is_strict_int(bad):
    with pytest.raises(ValidationError):
        Entities(amount_inr=bad)


@pytest.mark.parametrize("bad", ["240000", 240000.0, True])
def test_balances_are_strict_int(bad):
    from cashflow.contracts import ForecastRequest
    with pytest.raises(ValidationError):
        ForecastRequest(start_date=date(2026, 12, 1), opening_balance_inr=bad)
    with pytest.raises(ValidationError):
        SessionState(session_id="s", opening_balance_inr=bad)


def test_negative_minimum_balance_rejected_everywhere():
    from cashflow.contracts import ForecastRequest
    with pytest.raises(ValidationError):
        SessionState(session_id="s", min_balance_inr=-5)
    with pytest.raises(ValidationError):
        ForecastRequest(start_date=date(2026, 12, 1), opening_balance_inr=1, min_balance_inr=-5)


@pytest.mark.parametrize("bad", [True, "8", 8.0, 0, 27])
def test_week_counts_are_strict_and_bounded(bad):
    with pytest.raises(ValidationError):
        Entities(horizon_weeks=bad)
    with pytest.raises(ValidationError):
        SessionState(session_id="s", horizon_weeks=bad)


def test_bot_reply_guard_defaults_to_failed():
    from cashflow.contracts import BotReply, ResponseKind, ResponsePlan
    plan = ResponsePlan(kind=ResponseKind.HELP, session=SessionState(session_id="s"))
    assert BotReply(text="hi", plan=plan).guard_passed is False


def test_api_key_not_in_settings_repr(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "secret-xyz")
    assert "secret-xyz" not in repr(Settings.from_env())


def test_negative_opening_balance_is_allowed():
    # an overdrawn account is a valid starting point
    assert SessionState(session_id="s", opening_balance_inr=-5000).opening_balance_inr == -5000


def test_invalid_llm_mode_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "labb")
    with pytest.raises(ValueError):
        Settings.from_env()


def test_relative_db_path_resolves_from_repo_root(monkeypatch, tmp_path):
    from pathlib import Path
    monkeypatch.delenv("DB_PATH", raising=False)
    monkeypatch.chdir(tmp_path)                      # run from somewhere else
    expected = Path(__file__).resolve().parents[2] / "data" / "cashflow.db"
    assert Settings.from_env().db_path == str(expected)


def test_money_accepts_int_and_json_int():
    assert Entities(amount_inr=5000).amount_inr == 5000
    assert Entities.model_validate_json('{"amount_inr": 5000}').amount_inr == 5000


def test_defaults_have_one_source_of_truth(monkeypatch):
    from cashflow.contracts import (DEFAULT_HORIZON_WEEKS, DEFAULT_MIN_BALANCE_INR,
                                    ForecastRequest)
    monkeypatch.delenv("MIN_BALANCE_DEFAULT_INR", raising=False)
    monkeypatch.delenv("HORIZON_WEEKS_DEFAULT", raising=False)
    s = Settings.from_env()
    fr = ForecastRequest(start_date=date(2026, 12, 1), opening_balance_inr=1)
    ss = SessionState(session_id="x")
    assert s.min_balance_default_inr == fr.min_balance_inr == ss.min_balance_inr == DEFAULT_MIN_BALANCE_INR
    assert s.horizon_weeks_default == fr.horizon_weeks == ss.horizon_weeks == DEFAULT_HORIZON_WEEKS


def test_seed_json_is_not_stale():
    """data/seed_ledger.json must match seed.py (rerun `python data/seed.py` after edits)."""
    import json
    from pathlib import Path
    from seed import DEMO_OPENING_BALANCE_INR
    disk = json.loads((Path(__file__).resolve().parents[2] / "data/seed_ledger.json").read_text())
    assert disk["opening_balance_inr"] == DEMO_OPENING_BALANCE_INR
    assert disk["transactions"] == [t.model_dump(mode="json") for t in seed_transactions()]


def test_provide_info_intent_exists_for_bare_answers():
    from cashflow.contracts import Intent
    assert Intent("provide_info") is Intent.PROVIDE_INFO


@pytest.mark.parametrize("bad", [0, 11, True, "1"])
def test_choice_index_is_strict_and_bounded(bad):
    with pytest.raises(ValidationError):
        Entities(choice_index=bad)


def test_labelled_utterances_are_well_formed():
    """Every labelled line must use real intents, statuses and entity fields,
    so a typo cannot silently corrupt intent accuracy or slot F1."""
    import json
    from pathlib import Path
    from cashflow.contracts import DialogueStatus, Intent
    path = Path(__file__).resolve().parents[2] / "eval/labelled_utterances.jsonl"
    allowed = {"text", "intent", "entities", "session_status"}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        assert set(row) <= allowed and {"text", "intent", "entities"} <= set(row), f"line {n}"
        assert row["text"].strip(), f"line {n}: empty text"
        Intent(row["intent"])
        if "session_status" in row:
            DialogueStatus(row["session_status"])
        Entities.model_validate_json(json.dumps(row["entities"]))  # strict types, no unknown keys
