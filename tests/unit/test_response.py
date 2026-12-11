"""M4 unit tests: formatting and guard behaviour."""
from cashflow.response import extract_amounts, inr


def test_indian_grouping():
    assert [inr(x) for x in (500, 4000, 41500, 251500, 12000000, -8000)] == \
           ["₹500", "₹4,000", "₹41,500", "₹2,51,500", "₹1,20,00,000", "-₹8,000"]


def test_formatting_round_trips_through_extraction():
    for n in (4000, 41500, 251500, 12000000, -8000):
        assert extract_amounts(f"balance {inr(n)}.") == [n]


def test_dash_ranges_are_not_negative_amounts():
    assert extract_amounts("Weeks 3-8 change") == []


def test_preview_without_opening_balance_asks_for_it():
    """Regression: the CLI preview said 'No weekly closing balance changes' when no forecast existed."""
    import datetime as dt
    from cashflow.contracts import (Category, Direction, ResponseKind, ResponsePlan, SessionState,
                                    Transaction)
    from cashflow.response import TemplateResponder
    tx = Transaction(tx_id="T004", direction=Direction.INFLOW, category=Category.RECEIVABLE,
                     amount_inr=120000, date=dt.date(2027, 1, 4))
    plan = ResponsePlan(kind=ResponseKind.CONFIRM_CHANGE, session=SessionState(session_id="c"),
                        transaction=tx, diff=None)
    reply = TemplateResponder().render(plan)
    assert "opening balance" in reply.text and "No weekly" not in reply.text and reply.guard_passed


def test_every_reply_kind_passes_the_guard_with_an_empty_plan():
    """Regression (found in the lab LLM run): the HELP reply contained an example
    amount ("40k") that is not in any plan, so every HELP reply failed the guard."""
    from cashflow.contracts import ResponseKind, ResponsePlan, SessionState
    from cashflow.response import TemplateResponder
    for kind in ResponseKind:
        plan = ResponsePlan(kind=kind, session=SessionState(session_id="g", opening_balance_inr=240000))
        reply = TemplateResponder().render(plan)
        assert reply.guard_passed, f"{kind.value}: {reply.text!r}"
