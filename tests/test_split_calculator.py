import pytest

from app.services.split_calculator import (
    InvalidSplitError,
    split_equal,
    split_exact,
    split_percentage,
)


def test_split_equal_payer_1():
    result = split_equal(10000, [1, 2, 3], payer_id=1)
    assert result == {1: 3334, 2: 3333, 3: 3333}


def test_split_equal_payer_3():
    result = split_equal(10000, [1, 2, 3], payer_id=3)
    assert result == {3: 3334, 1: 3333, 2: 3333}


def test_split_equal_remainder_2_payer_2():
    result = split_equal(10001, [1, 2, 3], payer_id=2)
    assert result == {2: 3334, 1: 3334, 3: 3333}


@pytest.mark.parametrize("amount", [1, 2, 99, 10000, 10001])
def test_split_equal_always_sums_to_amount(amount):
    result = split_equal(amount, [1, 2, 3], payer_id=1)
    assert sum(result.values()) == amount


def test_split_exact_ok():
    splits = [
        {"user_id": 1, "share_paise": 5000},
        {"user_id": 2, "share_paise": 3000},
        {"user_id": 3, "share_paise": 2000},
    ]
    result = split_exact(10000, splits)
    assert result == {1: 5000, 2: 3000, 3: 2000}


def test_split_exact_wrong_sum_raises():
    splits = [
        {"user_id": 1, "share_paise": 5000},
        {"user_id": 2, "share_paise": 4000},
    ]
    with pytest.raises(InvalidSplitError):
        split_exact(10000, splits)


def test_split_exact_zero_share_raises():
    splits = [
        {"user_id": 1, "share_paise": 10000},
        {"user_id": 2, "share_paise": 0},
    ]
    with pytest.raises(InvalidSplitError):
        split_exact(10000, splits)


def test_split_exact_duplicate_user_raises():
    splits = [
        {"user_id": 1, "share_paise": 5000},
        {"user_id": 1, "share_paise": 5000},
    ]
    with pytest.raises(InvalidSplitError):
        split_exact(10000, splits)


def test_split_percentage_50_30_20():
    splits = [
        {"user_id": 1, "percent": 50},
        {"user_id": 2, "percent": 30},
        {"user_id": 3, "percent": 20},
    ]
    result = split_percentage(10000, splits, payer_id=1)
    assert result == {1: 5000, 2: 3000, 3: 2000}


def test_split_percentage_remainder_goes_to_payer_first():
    splits = [
        {"user_id": 1, "percent": 33},
        {"user_id": 2, "percent": 33},
        {"user_id": 3, "percent": 34},
    ]
    result = split_percentage(1001, splits, payer_id=1)
    assert result == {1: 331, 2: 330, 3: 340}


def test_split_percentage_sum_90_raises():
    splits = [
        {"user_id": 1, "percent": 50},
        {"user_id": 2, "percent": 40},
    ]
    with pytest.raises(InvalidSplitError):
        split_percentage(10000, splits, payer_id=1)


def test_split_percentage_zero_percent_raises():
    splits = [
        {"user_id": 1, "percent": 100},
        {"user_id": 2, "percent": 0},
    ]
    with pytest.raises(InvalidSplitError):
        split_percentage(10000, splits, payer_id=1)
