import pytest

from app.services.settle_up import simplify


def _assert_valid_settlement(balances, payments):
    non_zero_count = sum(1 for net in balances.values() if net != 0)
    assert len(payments) <= max(0, non_zero_count - 1)

    remaining = dict(balances)
    for payment in payments:
        assert payment["amount_paise"] > 0
        assert payment["from"] != payment["to"]
        remaining[payment["from"]] += payment["amount_paise"]
        remaining[payment["to"]] -= payment["amount_paise"]

    assert all(net == 0 for net in remaining.values())


def test_simplify_three_people():
    balances = {1: 4670, 2: 670, 3: -5340}
    payments = simplify(balances)
    assert payments == [
        {"from": 3, "to": 1, "amount_paise": 4670},
        {"from": 3, "to": 2, "amount_paise": 670},
    ]


def test_simplify_all_zero():
    assert simplify({1: 0, 2: 0}) == []


def test_simplify_empty():
    assert simplify({}) == []


def test_simplify_nonzero_sum_raises():
    with pytest.raises(ValueError):
        simplify({1: 100, 2: -50})


def test_simplify_tie_breaking_order():
    balances = {1: 5000, 2: -2000, 3: -2000, 4: -1000}
    payments = simplify(balances)
    assert payments == [
        {"from": 2, "to": 1, "amount_paise": 2000},
        {"from": 3, "to": 1, "amount_paise": 2000},
        {"from": 4, "to": 1, "amount_paise": 1000},
    ]


def test_simplify_six_people_invariants():
    balances = {
        1: 4500,
        2: 2300,
        3: 1200,
        4: -3100,
        5: -2900,
        6: -2000,
    }
    payments = simplify(balances)
    _assert_valid_settlement(balances, payments)
