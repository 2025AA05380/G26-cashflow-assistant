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
