"""Self-checks on the expected numbers: weeks chain, and opening + in - out = closing."""


def test_weeks_chain_and_balance(expected):
    opening = expected["request"]["opening_balance_inr"]
    for name, sc in expected["scenarios"].items():
        prev = opening
        for w in sc["weeks"]:
            assert w["opening_inr"] == prev, name
            assert w["opening_inr"] + w["inflows_inr"] - w["outflows_inr"] == w["closing_inr"], name
            assert w["lowest_daily_inr"] <= w["closing_inr"], name
            prev = w["closing_inr"]


def test_breach_flags_match_threshold(expected):
    m = expected["request"]["min_balance_inr"]
    for sc in expected["scenarios"].values():
        for w in sc["weeks"]:
            assert w["below_min"] == (w["lowest_daily_inr"] < m)
