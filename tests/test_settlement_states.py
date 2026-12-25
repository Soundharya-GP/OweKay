import pytest

from app.services.settlement_states import (
    CONFIRMED,
    PENDING,
    REJECTED,
    can_transition,
)


@pytest.mark.parametrize(
    "current,new,expected",
    [
        (PENDING, CONFIRMED, True),
        (PENDING, REJECTED, True),
        (PENDING, PENDING, False),
        (CONFIRMED, PENDING, False),
        (CONFIRMED, CONFIRMED, False),
        (CONFIRMED, REJECTED, False),
        (REJECTED, PENDING, False),
        (REJECTED, CONFIRMED, False),
        (REJECTED, REJECTED, False),
        ("UNKNOWN", CONFIRMED, False),
        (PENDING, "UNKNOWN", False),
    ],
)
def test_can_transition(current, new, expected):
    assert can_transition(current, new) is expected
