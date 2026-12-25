import pytest

from app.utils.pay_token import (
    PayLinkExpiredError,
    PayLinkInvalidError,
    load_pay_token,
    make_pay_token,
)

SECRET = "test-secret-key-for-pay-links"
MAX_AGE = 7 * 24 * 60 * 60


def test_pay_token_round_trip():
    payload = {
        "to_user_id": 1,
        "amount_paise": 4670,
        "group_id": 2,
        "from_user_id": 3,
    }
    token = make_pay_token(payload, SECRET)
    loaded = load_pay_token(token, SECRET, MAX_AGE)
    assert loaded == payload


def test_pay_token_tampered_signature():
    token = make_pay_token(
        {"to_user_id": 1, "amount_paise": 1000, "group_id": 2, "from_user_id": 3},
        SECRET,
    )
    i = -5
    replacement = "A" if token[i] != "A" else "B"
    tampered = token[:i] + replacement + token[i+1:]
    with pytest.raises(PayLinkInvalidError):
        load_pay_token(tampered, SECRET, MAX_AGE)


def test_pay_token_tampered_first_char():
    token = make_pay_token(
        {"to_user_id": 1, "amount_paise": 1000, "group_id": 2, "from_user_id": 3},
        SECRET,
    )
    replacement = "A" if token[0] != "A" else "B"
    tampered = replacement + token[1:]
    with pytest.raises(PayLinkInvalidError):
        load_pay_token(tampered, SECRET, MAX_AGE)


def test_pay_token_wrong_secret():
    token = make_pay_token(
        {"to_user_id": 1, "amount_paise": 1000, "group_id": 2, "from_user_id": 3},
        SECRET,
    )
    with pytest.raises(PayLinkInvalidError):
        load_pay_token(token, "wrong-secret", MAX_AGE)


def test_pay_token_expired():
    token = make_pay_token(
        {"to_user_id": 1, "amount_paise": 1000, "group_id": 2, "from_user_id": 3},
        SECRET,
    )
    with pytest.raises(PayLinkExpiredError):
        load_pay_token(token, SECRET, max_age=-1)


def test_pay_token_garbage():
    with pytest.raises(PayLinkInvalidError):
        load_pay_token("abc", SECRET, MAX_AGE)
