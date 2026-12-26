import pytest

from app.utils.money import format_inr


@pytest.mark.parametrize(
    "paise,expected",
    [
        (0, "₹0.00"),
        (5, "₹0.05"),
        (99, "₹0.99"),
        (100, "₹1.00"),
        (99999, "₹999.99"),
        (100000, "₹1,000.00"),
        (10000000, "₹1,00,000.00"),
        (12345678, "₹1,23,456.78"),
        (1234567890, "₹1,23,45,678.90"),
        (-15000, "-₹150.00"),
    ],
)
def test_format_inr(paise, expected):
    assert format_inr(paise) == expected
