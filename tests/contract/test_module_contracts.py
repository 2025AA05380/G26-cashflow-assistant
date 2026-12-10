"""Acceptance tests per module. They SKIP while a module is a stub and must pass
once the module lands. Do not weaken them; change expectations only via PR."""
from datetime import date

from cashflow.contracts import ForecastRequest
from conftest import call_or_skip
from seed import seed_transactions


def _req(expected):
    return ForecastRequest(**expected["request"])


def test_m3_engine_reproduces_base_forecast(expected):
    from cashflow.forecast import CashFlowForecastEngine
    res = call_or_skip(CashFlowForecastEngine().project, seed_transactions(), _req(expected))
    exp = expected["scenarios"]["base"]
    assert [w.closing_inr for w in res.weeks] == [w["closing_inr"] for w in exp["weeks"]]
    assert [w.lowest_daily_inr for w in res.weeks] == [w["lowest_daily_inr"] for w in exp["weeks"]]
    assert str(res.first_breach_date) == exp["first_breach_date"]
    assert (res.lowest_balance_inr, str(res.lowest_balance_date)) == \
           (exp["lowest_balance_inr"], exp["lowest_balance_date"])


def test_m3_affordability_salaries(expected):
    from cashflow.forecast import CashFlowForecastEngine
    exp = expected["affordability"]["uc5_salaries"]
    r = call_or_skip(CashFlowForecastEngine().affordability, seed_transactions(), _req(expected),
                     date.fromisoformat(exp["on_date"]), 0, "T007")
    assert (r.balance_before_inr, r.balance_after_inr, r.affordable, r.above_min,
            r.shortfall_to_min_inr) == \
           (exp["balance_before_inr"], exp["balance_after_inr"], exp["affordable"], exp["above_min"],
            exp["shortfall_to_min_inr"])


REF = date(2026, 12, 1)


def test_m1_rules_nlu_parses_indian_amounts():
    from cashflow.contracts import SessionState
    from cashflow.nlu import RulesNLU
    s = SessionState(session_id="t")
    for text, amount in [("Add rent of 40k on the 5th", 40000),
                         ("opening balance 2.4 lakh", 240000),
                         ("opening balance ₹2,50,000", 250000),
                         ("opening balance Rs 1.2 crore", 12000000)]:
        r = call_or_skip(RulesNLU(REF).parse, text, s)
        assert r.entities.amount_inr == amount, text


import pytest  # noqa: E402


@pytest.mark.parametrize("text,expected_date", [
    ("Hotel Lumbini will pay on 4 Jan, not 8 Jan", date(2027, 1, 4)),   # wraps into next year
    ("Move the Sharma invoice to 22 December", date(2026, 12, 22)),
    ("12k on 18th December", date(2026, 12, 18)),
    ("Can I pay salaries on the 30th?", date(2026, 12, 30)),            # day only -> this month
    ("Add rent of 5000 on 1 December", date(2026, 12, 1)),              # reference day itself
])
def test_m1_year_inference_from_reference_date(text, expected_date):
    from cashflow.contracts import SessionState
    from cashflow.nlu import RulesNLU
    r = call_or_skip(RulesNLU(REF).parse, text, SessionState(session_id="t"))
    assert r.entities.date == expected_date


def test_m1_negative_amount_reported_not_raised():
    from cashflow.contracts import SessionState
    from cashflow.nlu import RulesNLU
    r = call_or_skip(RulesNLU(REF).parse, "Add a supplier payment of -5000 on 10 December",
                     SessionState(session_id="t"))
    assert r.entities.amount_inr is None and r.errors


@pytest.mark.parametrize("text,amounts", [
    ("Balance goes from ₹2,51,500 to ₹41,500.", [251500, 41500]),
    ("Lowest point: -₹8,000 on 7 Jan 2027.", [-8000]),
    ("Lowest point: −₹8,000 on 7 Jan 2027.", [-8000]),       # Unicode minus
    ("Lowest point: ₹-8,000.", [-8000]),
    ("Rs 1,20,000 due; Western style ₹120,000 too.", [120000, 120000]),
    ("Opening balance 2,51,500 set.", [251500]),                 # comma-grouped, no ₹
    ("That is about 1.2 lakh.", [120000]),
    ("Invoice INV-101 (T002) is due 15 Dec 2026, in week 3.", []),  # ids, dates, weeks ignored
    ("Only 9500 left after that.", [9500]),                         # bare 4+ digits still checked
    ("Due in 2027, week 6.", []),                                   # bare year ignored
])
def test_m4_extract_amounts_handles_indian_format_and_negatives(text, amounts):
    from cashflow.response import extract_amounts
    assert call_or_skip(extract_amounts, text) == amounts


def _uc5_plan():
    from cashflow.contracts import (AffordabilityResult, ResponseKind, ResponsePlan,
                                    SessionState)
    t004 = next(t for t in seed_transactions() if t.tx_id == "T004")
    return ResponsePlan(
        kind=ResponseKind.AFFORDABILITY,
        session=SessionState(session_id="uc5", opening_balance_inr=240000),
        affordability=AffordabilityResult(
            on_date=date(2026, 12, 30), scheduled_tx_id="T007", balance_before_inr=251500,
            balance_after_inr=41500, affordable=True, above_min=False, shortfall_to_min_inr=8500),
        suggestions=[t004])


UC5_REPLY = ("Yes. Your balance goes from ₹2,51,500 to ₹41,500, which is ₹8,500 below your "
             "₹50,000 buffer. Hotel Lumbini Grand owes ₹1,20,000; asking them to pay earlier would help.")


def test_m4_guard_accepts_correct_uc5_reply_with_derived_numbers():
    from cashflow.response import RupeeGuard
    r = call_or_skip(RupeeGuard().check, UC5_REPLY, _uc5_plan())
    assert r.passed and r.unexpected == []


def test_m4_guard_rejects_invented_number():
    from cashflow.response import RupeeGuard
    bad = UC5_REPLY.replace("₹8,500", "₹9,500")
    r = call_or_skip(RupeeGuard().check, bad, _uc5_plan())
    assert not r.passed and r.unexpected == [9500]


UC4_CLARIFY_REPLY = ("Two Sharma Caterers invoices match: INV-101 (T002) for ₹50,000 due 15 Dec 2026, "
                     "and INV-114 (T003) for ₹35,000 due 10 Jan 2027. Which one do you mean?")


def test_m4_guard_ignores_identifiers_in_uc4_clarification():
    from cashflow.contracts import ResponseKind, ResponsePlan, SessionState
    from cashflow.response import RupeeGuard
    cands = [t for t in seed_transactions() if t.tx_id in ("T002", "T003")]
    plan = ResponsePlan(kind=ResponseKind.CLARIFY, session=SessionState(session_id="uc4"),
                        candidates=cands)
    r = call_or_skip(RupeeGuard().check, UC4_CLARIFY_REPLY, plan)
    assert r.passed and r.numbers_found == [50000, 35000]


def test_m4_guard_compares_magnitudes_for_deltas():
    from cashflow.contracts import (ForecastDiff, ResponseKind, ResponsePlan, SessionState,
                                    WeekDelta)
    from cashflow.response import RupeeGuard
    plan = ResponsePlan(kind=ResponseKind.CHANGE_APPLIED, session=SessionState(session_id="d"),
                        diff=ForecastDiff(changed_tx_ids=["NEW"], weeks=[WeekDelta(
                            week_index=3, before_closing_inr=226500, after_closing_inr=214500,
                            delta_inr=-12000)]))
    r = call_or_skip(RupeeGuard().check, "Week 3 drops by ₹12,000 to ₹2,14,500.", plan)
    assert r.passed


def _aff(above_min=False):
    from cashflow.contracts import AffordabilityResult
    return AffordabilityResult(on_date=date(2026, 12, 30), scheduled_tx_id="T007",
                               balance_before_inr=251500, balance_after_inr=41500, affordable=True,
                               above_min=above_min, shortfall_to_min_inr=0 if above_min else 8500)


def test_m2_suggestion_rule_picks_largest_one_off_receivable_after_date():
    from cashflow.dialogue import suggest_receivables
    got = call_or_skip(suggest_receivables, seed_transactions(), _aff(), date(2027, 1, 25))
    assert [t.tx_id for t in got] == ["T004"]  # beats T003 (35k); T005 is recurring; T001 is sales


def test_m2_no_suggestion_when_above_minimum():
    from cashflow.dialogue import suggest_receivables
    assert call_or_skip(suggest_receivables, seed_transactions(), _aff(True), date(2027, 1, 25)) == []


def test_m2_suggestion_respects_horizon():
    from cashflow.dialogue import suggest_receivables
    got = call_or_skip(suggest_receivables, seed_transactions(), _aff(), date(2027, 1, 7))
    assert got == []  # T004 (8 Jan) and T003 (10 Jan) are both beyond a 7 Jan horizon


def _pending(status):
    from cashflow.contracts import DialogueStatus, Intent, PendingAction, SessionState
    return SessionState(session_id="p", status=status,
                        pending=PendingAction(intent=Intent.ADD_TRANSACTION, missing_slots=["recurrence"]))


@pytest.mark.parametrize("text,status,check", [
    ("2.4 lakh", "collecting_slots", lambda e: e.amount_inr == 240000),
    ("just once", "collecting_slots", lambda e: e.recurrence and e.recurrence.value == "none"),
    ("the 50k one", "clarifying", lambda e: e.amount_inr == 50000),
    ("the first one", "clarifying", lambda e: e.choice_index == 1),
])
def test_m1_bare_answers_are_provide_info(text, status, check):
    from cashflow.contracts import DialogueStatus, Intent
    from cashflow.nlu import RulesNLU
    r = call_or_skip(RulesNLU(REF).parse, text, _pending(DialogueStatus(status)))
    assert r.intent == Intent.PROVIDE_INFO, text
    assert check(r.entities), text


def test_m1_off_topic_while_pending_is_still_out_of_scope():
    from cashflow.contracts import DialogueStatus, Intent
    from cashflow.nlu import RulesNLU
    r = call_or_skip(RulesNLU(REF).parse, "what's the weather like?",
                     _pending(DialogueStatus.COLLECTING_SLOTS))
    assert r.intent == Intent.OUT_OF_SCOPE


@pytest.mark.parametrize("text,intent", [("yes", "confirm"), ("go ahead", "confirm"),
                                         ("no", "deny"), ("cancel that", "deny")])
def test_m1_confirmation_answers(text, intent):
    from cashflow.contracts import DialogueStatus
    from cashflow.nlu import RulesNLU
    r = call_or_skip(RulesNLU(REF).parse, text, _pending(DialogueStatus.AWAITING_CONFIRMATION))
    assert r.intent.value == intent


@pytest.mark.parametrize("query,expected", [
    ("sharma", ["T002", "T003"]), ("Hotel Lumbini", ["T004"]),
    ("INV-101", ["T002"]), ("Reliance", []),
])
def test_m3_find_is_case_insensitive_substring(query, expected, tmp_path):
    from cashflow.store import SQLiteLedgerRepository
    repo = call_or_skip(SQLiteLedgerRepository, str(tmp_path / "f.db"))
    call_or_skip(repo.reset)
    assert [t.tx_id for t in repo.find(counterparty=query)] == expected


@pytest.mark.parametrize("text,counterparty", [
    ("Move the Sharma invoice to 22 December", "sharma"),
    ("Hotel Lumbini will pay on 4 Jan, not 8 Jan", "hotel lumbini"),
    ("Delete the Reliance invoice", "reliance"),
    ("Add a payment to Packwell Packaging", "packwell packaging"),
])
def test_m1_counterparty_is_name_only(text, counterparty):
    from cashflow.contracts import SessionState
    from cashflow.nlu import RulesNLU
    r = call_or_skip(RulesNLU(REF).parse, text, SessionState(session_id="t"))
    assert (r.entities.counterparty or "").strip().lower() == counterparty


@pytest.mark.parametrize("text,direction", [
    ("Add a payment to Packwell Packaging", "outflow"),
    ("Add rent of 40k on the 5th every month", "outflow"),
    ("Add a payment from Techpark Canteen of 45k on 20 December", "inflow"),
    ("Hotel Lumbini will pay 1.2 lakh on 8 Jan", "inflow"),
])
def test_m1_direction_is_inferred(text, direction):
    from cashflow.contracts import SessionState
    from cashflow.nlu import RulesNLU
    r = call_or_skip(RulesNLU(REF).parse, text, SessionState(session_id="t"))
    assert r.entities.direction is not None and r.entities.direction.value == direction


@pytest.mark.parametrize("status", ["idle", "awaiting_confirmation"])
def test_m1_make_it_is_update_not_provide_info(status):
    from cashflow.contracts import DialogueStatus, Intent
    from cashflow.nlu import RulesNLU
    r = call_or_skip(RulesNLU(REF).parse, "sorry, make it 1.1 lakh", _pending(DialogueStatus(status)))
    assert r.intent == Intent.UPDATE_TRANSACTION
    assert r.entities.amount_inr == 110000 and r.entities.reference == "it"
