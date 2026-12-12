from collections import defaultdict

from app.repositories import expense_repository, settlement_repository
from app.services import balance_service
from app.services.group_service import GroupNotFoundError
from app.services.settle_up import simplify
from app.utils.money import paise_to_rupees


def _apply_pair_debt(pair_net, payer_id, debtor_id, amount_paise):
    if debtor_id < payer_id:
        pair_net[(debtor_id, payer_id)] += amount_paise
    else:
        pair_net[(payer_id, debtor_id)] -= amount_paise


def _count_naive_payments(group_id):
    expense_rows = expense_repository.get_pairwise_debts_by_group(group_id)
    settlement_rows = settlement_repository.get_pairwise_settlements_by_group(
        group_id
    )

    # Canonical pair (smaller_id, larger_id):
    # positive net => smaller_id owes larger_id
    # negative net => larger_id owes smaller_id
    pair_net = defaultdict(int)
    for payer_id, debtor_id, share_paise in expense_rows:
        _apply_pair_debt(pair_net, payer_id, debtor_id, share_paise)

    # A settlement from A to B counts as money B now owes back to A
    for from_user_id, to_user_id, amount_paise in settlement_rows:
        _apply_pair_debt(pair_net, from_user_id, to_user_id, amount_paise)

    return sum(1 for net in pair_net.values() if net != 0)


def get_settle_up_plan(group_id):
    balance_data = balance_service.get_group_balances(group_id)

    balances = {}
    names = {}
    for entry in balance_data["balances"]:
        user_id = entry["user_id"]
        balances[user_id] = entry["net_paise"]
        names[user_id] = entry["name"]

    raw_payments = simplify(balances)
    before_count = _count_naive_payments(group_id)

    payments = [
        {
            "from_user_id": payment["from"],
            "from_name": names[payment["from"]],
            "to_user_id": payment["to"],
            "to_name": names[payment["to"]],
            "amount_paise": payment["amount_paise"],
            "amount_rupees": paise_to_rupees(payment["amount_paise"]),
        }
        for payment in raw_payments
    ]

    return {
        "group_id": group_id,
        "before_count": before_count,
        "after_count": len(payments),
        "payments": payments,
    }
