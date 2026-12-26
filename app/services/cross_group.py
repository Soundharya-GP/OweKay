def net_across_groups(me_id: int, plans: dict) -> dict:
    """Net settle-up payments across multiple groups from me_id's perspective.

    Args:
        me_id: The authenticated user's ID.
        plans: Mapping of group_id -> {
            "group_name": str,
            "payments": [{"from": int, "to": int, "amount_paise": int}, ...],
        }.

    Returns:
        Mapping of other_user_id -> {
            "net_paise": int,  # (what they pay me) - (what I pay them)
            "groups": [
                {
                    "group_id": int,
                    "group_name": str,
                    "amount_paise": int,
                    "direction": "you_pay" | "they_pay",
                },
                ...,
            ],
        }, including only users who appear in a payment with me_id.
    """
    result = {}

    for group_id, group in plans.items():
        group_name = group["group_name"]

        for payment in group["payments"]:
            from_id = payment["from"]
            to_id = payment["to"]
            amount = payment["amount_paise"]

            if from_id == me_id:
                other_id = to_id
                direction = "you_pay"
                change = -amount          # their net goes DOWN
            elif to_id == me_id:
                other_id = from_id
                direction = "they_pay"
                change = amount         # their net goes UP
            else:
                continue                   # payment doesn't involve me → skip it

            entry = result.setdefault(other_id, {"net_paise": 0, "groups": []})
            entry["net_paise"] += change
            entry["groups"].append({
                "group_id": group_id,
                "group_name": group_name,
                "amount_paise": amount,
                "direction": direction,
            })

    return result
