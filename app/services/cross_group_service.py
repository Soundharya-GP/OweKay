from datetime import datetime, timezone
import uuid

from sqlalchemy.exc import IntegrityError

from app.models.activity import Activity
from app.models.settlement import Settlement
from app.repositories import settlement_repository
from app.services import (
    group_service,
    settle_up_service,
    user_service,
)
from app.services.cross_group import net_across_groups
from app.services.settlement_service import (
    IdempotencyConflictError,
    InvalidSettlementError,
    InvalidStateTransitionError,
    NotSettlementReceiverError,
    SettlementNotFoundError,
)
from app.services.settlement_states import CONFIRMED, PENDING, can_transition
from app.utils.money import paise_to_rupees
from app.utils.upi import build_upi_link, make_qr_png_base64


def _direction_label(net_paise):
    if net_paise > 0:
        return "they_pay_you"
    if net_paise < 0:
        return "you_pay_them"
    return "even"


def _build_batch_response(batch, me_user, cp_user, created):
    batch_id = batch[0].batch_id
    net_paise = sum(
        s.amount_paise if s.to_user_id == me_user.id else -s.amount_paise
        for s in batch
    )
    net_abs = abs(net_paise)
    net_rupees = paise_to_rupees(net_abs)

    if net_abs > 0 and cp_user.upi_id:
        upi_link = build_upi_link(
            cp_user.upi_id,
            cp_user.name,
            net_abs,
            f"OweKay-Batch-{batch_id[:8]}",
        )
        qr_png_base64 = make_qr_png_base64(upi_link)
    else:
        upi_link = None
        qr_png_base64 = None

    return {
        "created": created,
        "batch_id": batch_id,
        "net_paise": net_paise,
        "net_rupees": paise_to_rupees(net_paise),
        "payer": {"user_id": me_user.id, "name": me_user.name},
        "receiver": {"user_id": cp_user.id, "name": cp_user.name},
        "settlements": [s.to_dict() for s in batch],
        "upi_link": upi_link,
        "qr_png_base64": qr_png_base64,
    }


def get_cross_group_summary(me_id):
    my_groups = group_service.get_user_groups(me_id)
    group_ids = [g.id for g in my_groups]

    plans = {}
    user_names = {}
    for group in my_groups:
        plan = settle_up_service.get_settle_up_plan(group.id)
        plans[group.id] = {
            "group_name": group.name,
            "payments": [
                {
                    "from": p["from_user_id"],
                    "to": p["to_user_id"],
                    "amount_paise": p["amount_paise"],
                }
                for p in plan["payments"]
            ],
        }
        for member in group.members:
            user_names[member.user_id] = member.user.name

    netted = net_across_groups(me_id, plans)

    counterparties = []
    total_before = 0
    total_after = 0

    for other_id in sorted(netted.keys()):
        entry = netted[other_id]
        net_paise = entry["net_paise"]
        groups_list = entry["groups"]
        payments_before = len(groups_list)
        payments_after = 1 if net_paise != 0 else 0
        pending = settlement_repository.find_pending_between_users_in_groups(
            me_id, other_id, group_ids
        )

        total_before += payments_before
        total_after += payments_after

        name = user_names.get(other_id)
        if name is None:
            name = user_service.get_user(other_id).name

        counterparties.append(
            {
                "user_id": other_id,
                "name": name,
                "net_paise": net_paise,
                "net_rupees": paise_to_rupees(net_paise),
                "direction": _direction_label(net_paise),
                "groups": groups_list,
                "payments_before": payments_before,
                "payments_after": payments_after,
                "has_pending": len(pending) > 0,
            }
        )

    return {
        "counterparties": counterparties,
        "total_payments_before": total_before,
        "total_payments_after": total_after,
    }


def _resolve_existing_batch(existing_batch, me_user, cp_user):
    involved_ids = set()
    for s in existing_batch:
        involved_ids.add(s.from_user_id)
        involved_ids.add(s.to_user_id)
    if involved_ids != {me_user.id, cp_user.id}:
        raise IdempotencyConflictError(
            "Idempotency-Key already used with a different request"
        )
    return _build_batch_response(existing_batch, me_user, cp_user, created=False)


def execute_cross_group_settlement(me_id, counterparty_user_id, idempotency_key):
    if (
        not isinstance(idempotency_key, str)
        or not idempotency_key.strip()
        or len(idempotency_key.strip()) > 52
    ):
        raise InvalidSettlementError(
            "Idempotency-Key header is required (max 52 chars for cross-group)"
        )
    key = idempotency_key.strip()

    if counterparty_user_id == me_id:
        raise InvalidSettlementError(
            "counterparty_user_id cannot be yourself"
        )

    me_user = user_service.get_user(me_id)
    cp_user = user_service.get_user(counterparty_user_id)

    existing_batch = settlement_repository.find_by_idempotency_prefix(key)
    if existing_batch:
        return _resolve_existing_batch(existing_batch, me_user, cp_user)

    summary = get_cross_group_summary(me_id)
    cp_entry = next(
        (
            c
            for c in summary["counterparties"]
            if c["user_id"] == counterparty_user_id
        ),
        None,
    )
    if cp_entry is None or not cp_entry["groups"]:
        raise InvalidSettlementError("No shared debts with this user")

    if cp_entry["net_paise"] > 0:
        raise InvalidSettlementError(
            f"you are owed; ask {cp_user.name} to settle"
        )

    if cp_entry["has_pending"]:
        raise InvalidStateTransitionError(
            "There is already a pending settlement with this user"
        )

    batch_id = str(uuid.uuid4())
    settlements = []
    activities = []

    for g in cp_entry["groups"]:
        group_id = g["group_id"]
        amount_paise = g["amount_paise"]
        if g["direction"] == "you_pay":
            from_id, to_id = me_id, counterparty_user_id
        else:
            from_id, to_id = counterparty_user_id, me_id

        row_key = f"{key}:{group_id}"
        if len(row_key) > 64:
            raise InvalidSettlementError(
                "Idempotency-Key is too long for group ID"
            )

        settlements.append(
            Settlement(
                group_id=group_id,
                from_user_id=from_id,
                to_user_id=to_id,
                amount_paise=amount_paise,
                idempotency_key=row_key,
                status=PENDING,
                batch_id=batch_id,
            )
        )
        activities.append(
            Activity(
                group_id=group_id,
                user_id=me_id,
                message=(
                    f"{me_user.name} settled "
                    f"₹{paise_to_rupees(amount_paise)} with {cp_user.name} "
                    "via cross-group netting (awaiting confirmation)"
                ),
            )
        )

    try:
        saved_batch = settlement_repository.add_batch_with_activities(
            settlements, activities
        )
    except IntegrityError:
        existing_batch = settlement_repository.find_by_idempotency_prefix(key)
        if existing_batch:
            return _resolve_existing_batch(existing_batch, me_user, cp_user)
        raise

    return _build_batch_response(saved_batch, me_user, cp_user, created=True)


def _is_batch_creator(batch, me_id):
    # Net flow for me_id across the batch: negative means me_id is the net payer (creator)
    net_for_me = sum(
        s.amount_paise if s.to_user_id == me_id else -s.amount_paise
        for s in batch
    )
    if net_for_me < 0:
        return True
    if net_for_me > 0:
        return False

    # Equal-and-opposite net == 0: check the creation Activity logged in batch's first group
    first_s = batch[0]
    creation_activity = (
        Activity.query.filter_by(
            group_id=first_s.group_id, created_at=first_s.created_at
        )
        .filter(Activity.message.like("%via cross-group netting%"))
        .first()
    )
    if creation_activity is not None:
        return creation_activity.user_id == me_id
    return False


def resolve_cross_group_batch(me_id, batch_id, target_status):
    batch = settlement_repository.find_by_batch_id(batch_id)
    if not batch:
        raise SettlementNotFoundError("Cross-group batch not found")

    involved_ids = set()
    for s in batch:
        involved_ids.add(s.from_user_id)
        involved_ids.add(s.to_user_id)
    if me_id not in involved_ids:
        raise SettlementNotFoundError("Cross-group batch not found")

    if _is_batch_creator(batch, me_id):
        raise NotSettlementReceiverError(
            "Only the other person can confirm or reject this batch"
        )

    for s in batch:
        if not can_transition(s.status, target_status):
            raise InvalidStateTransitionError(
                f"Cannot transition batch settlement {s.id} from {s.status} to {target_status}"
            )

    me_user = user_service.get_user(me_id)
    verb = "confirmed" if target_status == CONFIRMED else "rejected"
    activities = [
        Activity(
            group_id=s.group_id,
            user_id=me_id,
            message=(
                f"{me_user.name} {verb} cross-group settlement "
                f"₹{paise_to_rupees(s.amount_paise)}"
            ),
        )
        for s in batch
    ]

    rows_updated = settlement_repository.transition_batch_with_activities(
        batch_id=batch_id,
        new_status=target_status,
        resolved_at=datetime.now(timezone.utc),
        expected_count=len(batch),
        activities=activities,
    )
    if rows_updated != len(batch):
        raise InvalidStateTransitionError(
            "Batch has already been resolved or partially modified"
        )

    updated = settlement_repository.find_by_batch_id(batch_id)
    return {
        "batch_id": batch_id,
        "status": target_status,
        "settlements": [s.to_dict() for s in updated],
    }


def get_pending_batches_for_user(me_id):
    rows = settlement_repository.find_pending_batches_for_user(me_id)
    grouped = {}
    for row in rows:
        grouped.setdefault(row.batch_id, []).append(row)

    waiting_for_me = []
    started_by_me = []

    for batch_id, batch in grouped.items():
        other_id = next(
            uid
            for s in batch
            for uid in (s.from_user_id, s.to_user_id)
            if uid != me_id
        )
        other_user = user_service.get_user(other_id)
        net_for_me = sum(
            s.amount_paise if s.to_user_id == me_id else -s.amount_paise
            for s in batch
        )
        entry = {
            "batch_id": batch_id,
            "other_user_id": other_id,
            "other_name": other_user.name,
            "net_paise": net_for_me,
            "count": len(batch),
            "created_at": batch[0].created_at,
        }
        if _is_batch_creator(batch, me_id):
            started_by_me.append(entry)
        else:
            waiting_for_me.append(entry)

    return {
        "waiting_for_me": waiting_for_me,
        "started_by_me": started_by_me,
    }
