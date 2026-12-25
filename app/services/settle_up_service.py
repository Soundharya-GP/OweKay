from collections import defaultdict

from flask import current_app

from app.repositories import expense_repository, settlement_repository
from app.services import balance_service, group_service
from app.services.group_service import GroupNotFoundError
from app.services.settle_up import simplify
from app.services.settlement_states import PENDING
from app.utils.money import paise_to_rupees
from app.utils.pay_token import make_pay_token
from app.utils.upi import (
    build_upi_link,
    build_whatsapp_link,
    make_qr_png_base64,
)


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
    group = group_service.get_group(group_id)
    balance_data = balance_service.get_group_balances(group_id)

    balances = {}
    names = {}
    for entry in balance_data["balances"]:
        user_id = entry["user_id"]
        balances[user_id] = entry["net_paise"]
        names[user_id] = entry["name"]

    upi_ids = {member.user_id: member.user.upi_id for member in group.members}
    note = f"SettleUp-{group.name}"

    raw_payments = simplify(balances)
    before_count = _count_naive_payments(group_id)

    payments = []
    for payment in raw_payments:
        from_user_id = payment["from"]
        to_user_id = payment["to"]
        amount_paise = payment["amount_paise"]
        amount_rupees = paise_to_rupees(amount_paise)

        receiver_upi_id = upi_ids.get(to_user_id)
        if not receiver_upi_id:
            upi_missing = True
            upi_link = None
            qr_png_base64 = None
        else:
            upi_missing = False
            upi_link = build_upi_link(
                receiver_upi_id, names[to_user_id], amount_paise, note
            )
            qr_png_base64 = make_qr_png_base64(upi_link)

        token = make_pay_token(
            {
                "to_user_id": to_user_id,
                "amount_paise": amount_paise,
                "group_id": group_id,
                "from_user_id": from_user_id,
            },
            secret=current_app.config["SECRET_KEY"],
        )

        pay_url = f"{current_app.config['PUBLIC_BASE_URL']}/pay/{token}"
        whatsapp_link = build_whatsapp_link(
            names[from_user_id], amount_rupees, group.name, pay_url, receiver_upi_id
        )
        
        payments.append(
            {
                "from_user_id": from_user_id,
                "from_name": names[from_user_id],
                "to_user_id": to_user_id,
                "to_name": names[to_user_id],
                "amount_paise": amount_paise,
                "amount_rupees": amount_rupees,
                "upi_missing": upi_missing,
                "upi_link": upi_link,
                "qr_png_base64": qr_png_base64,
                "whatsapp_link": whatsapp_link,
                "pay_url": pay_url,
            }
        )

    pending_rows = settlement_repository.find_by_group(group_id, status=PENDING)
    pending_settlements = [
        {
            "id": s.id,
            "from_user_id": s.from_user_id,
            "from_name": names.get(s.from_user_id, s.from_user.name),
            "to_user_id": s.to_user_id,
            "to_name": names.get(s.to_user_id, s.to_user.name),
            "amount_paise": s.amount_paise,
            "amount_rupees": paise_to_rupees(s.amount_paise),
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in pending_rows
    ]

    return {
        "group_id": group_id,
        "before_count": before_count,
        "after_count": len(payments),
        "payments": payments,
        "pending_settlements": pending_settlements,
    }
