from app.services.cross_group import net_across_groups


def test_single_group_me_pays():
    plans = {
        1: {
            "group_name": "Goa Trip",
            "payments": [{"from": 10, "to": 20, "amount_paise": 15000}],
        }
    }
    result = net_across_groups(10, plans)
    assert result == {
        20: {
            "net_paise": -15000,
            "groups": [
                {
                    "group_id": 1,
                    "group_name": "Goa Trip",
                    "amount_paise": 15000,
                    "direction": "you_pay",
                }
            ],
        }
    }


def test_two_groups_opposite_directions():
    plans = {
        1: {
            "group_name": "Goa Trip",
            "payments": [{"from": 10, "to": 20, "amount_paise": 15000}],
        },
        2: {
            "group_name": "Dinner",
            "payments": [{"from": 20, "to": 10, "amount_paise": 10000}],
        },
    }
    result = net_across_groups(10, plans)
    assert result[20]["net_paise"] == -5000
    assert len(result[20]["groups"]) == 2


def test_equal_and_opposite_nets_to_zero():
    plans = {
        1: {
            "group_name": "Goa Trip",
            "payments": [{"from": 10, "to": 20, "amount_paise": 10000}],
        },
        2: {
            "group_name": "Dinner",
            "payments": [{"from": 20, "to": 10, "amount_paise": 10000}],
        },
    }
    result = net_across_groups(10, plans)
    assert result[20]["net_paise"] == 0
    assert len(result[20]["groups"]) == 2


def test_ignores_payments_not_involving_me():
    plans = {
        1: {
            "group_name": "Goa Trip",
            "payments": [{"from": 20, "to": 30, "amount_paise": 8000}],
        }
    }
    assert net_across_groups(10, plans) == {}


def test_two_different_people_kept_separate():
    plans = {
        1: {
            "group_name": "Goa Trip",
            "payments": [
                {"from": 10, "to": 20, "amount_paise": 5000},
                {"from": 30, "to": 10, "amount_paise": 7000},
            ],
        }
    }
    result = net_across_groups(10, plans)
    assert set(result.keys()) == {20, 30}
    assert result[20]["net_paise"] == -5000
    assert result[30]["net_paise"] == 7000


def test_empty_plans():
    assert net_across_groups(10, {}) == {}
