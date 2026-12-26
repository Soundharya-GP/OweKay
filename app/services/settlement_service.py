from datetime import datetime, timezone
import re

from sqlalchemy.exc import IntegrityError

from app.models.activity import Activity
from app.models.settlement import Settlement
from app.repositories import settlement_repository
from app.services import group_service
from app.services.group_service import GroupNotFoundError
from app.services.settlement_states import (
    CONFIRMED,
    PENDING,
    REJECTED,
    can_transition,
)
from app.utils.money import paise_to_rupees

UTR_PATTERN = re.compile(r"^[A-Za-z0-9]{6,30}$")
VALID_STATUSES = {PENDING, CONFIRMED, REJECTED}


class InvalidSettlementError(Exception):
    pass


class IdempotencyConflictError(Exception):
    pass


class SettlementNotFoundError(Exception):
    pass


class NotSettlementReceiverError(Exception):
    pass


class InvalidStateTransitionError(Exception):
    pass


def _normalize_utr(utr_ref):
    if utr_ref is None:
        return None
    if not isinstance(utr_ref, str):
        raise InvalidSettlementError("utr_ref must be a string")
    clean = utr_ref.strip()
    if not clean:
        return None
    if not UTR_PATTERN.match(clean):
        raise InvalidSettlementError(
            "utr_ref must be 6 to 30 letters or digits"
        )
    return clean


def _matches_request(
    existing, group_id, from_user_id, to_user_id, amount_paise, utr_ref
):
    return (
        existing.group_id == group_id
        and existing.from_user_id == from_user_id
        and existing.to_user_id == to_user_id
        and existing.amount_paise == amount_paise
        and existing.utr_ref == utr_ref
    )


def _resolve_existing(
    existing, group_id, from_user_id, to_user_id, amount_paise, utr_ref
):
    if _matches_request(
        existing, group_id, from_user_id, to_user_id, amount_paise, utr_ref
    ):
        return existing, False
    raise IdempotencyConflictError(
        "Idempotency-Key already used with a different request"
    )


def record_settlement(
    group_id,
    from_user_id,
    to_user_id,
    amount_paise,
    idempotency_key,
    utr_ref=None,
):
    if (
        not isinstance(idempotency_key, str)
        or not idempotency_key.strip()
        or len(idempotency_key.strip()) > 64
    ):
        raise InvalidSettlementError(
            "Idempotency-Key header is required (max 64 chars)"
        )
    key = idempotency_key.strip()

    clean_utr = _normalize_utr(utr_ref)

    if (
        isinstance(amount_paise, bool)
        or not isinstance(amount_paise, int)
        or amount_paise <= 0
    ):
        raise InvalidSettlementError("amount_paise must be an integer greater than 0")

    if from_user_id == to_user_id:
        raise InvalidSettlementError("from_user_id and to_user_id cannot be the same")

    group = group_service.get_group(group_id)

    member_names = {m.user_id: m.user.name for m in group.members}
    if from_user_id not in member_names:
        raise InvalidSettlementError(
            f"User {from_user_id} is not a member of the group"
        )
    if to_user_id not in member_names:
        raise InvalidSettlementError(
            f"User {to_user_id} is not a member of the group"
        )

    existing = settlement_repository.find_by_idempotency_key(key)
    if existing is not None:
        return _resolve_existing(
            existing, group_id, from_user_id, to_user_id, amount_paise, clean_utr
        )

    settlement = Settlement(
        group_id=group_id,
        from_user_id=from_user_id,
        to_user_id=to_user_id,
        amount_paise=amount_paise,
        idempotency_key=key,
        status=PENDING,
        utr_ref=clean_utr,
    )
    activity = Activity(
        group_id=group_id,
        user_id=from_user_id,
        message=(
            f"{member_names[from_user_id]} marked "
            f"₹{paise_to_rupees(amount_paise)} as paid to "
            f"{member_names[to_user_id]} (awaiting confirmation)"
        ),
    )

    try:
        saved = settlement_repository.add_settlement_with_activity(
            settlement, activity
        )
        return saved, True
    except IntegrityError:
        existing = settlement_repository.find_by_idempotency_key(key)
        if existing is not None:
            return _resolve_existing(
                existing,
                group_id,
                from_user_id,
                to_user_id,
                amount_paise,
                clean_utr,
            )
        raise


def list_settlements(group_id, status=None):
    group_service.get_group(group_id)
    if status is not None and status not in VALID_STATUSES:
        raise InvalidSettlementError(
            "status must be PENDING, CONFIRMED, or REJECTED"
        )
    return settlement_repository.find_by_group(group_id, status=status)


def resolve_settlement(group_id, settlement_id, actor_user_id, target_status):
    settlement = settlement_repository.find_by_id_and_group(
        settlement_id, group_id
    )
    if settlement is None:
        raise SettlementNotFoundError("Settlement not found")

    if settlement.to_user_id != actor_user_id:
        raise NotSettlementReceiverError(
            "Only the receiver can confirm or reject this settlement"
        )

    if settlement.batch_id is not None:
        raise InvalidStateTransitionError(
            "part of a cross-group batch — confirm the batch"
        )

    if not can_transition(settlement.status, target_status):
        raise InvalidStateTransitionError(
            f"Cannot transition settlement from {settlement.status} to {target_status}"
        )

    verb = "confirmed" if target_status == CONFIRMED else "rejected"
    activity = Activity(
        group_id=group_id,
        user_id=actor_user_id,
        message=(
            f"{settlement.to_user.name} {verb} "
            f"₹{paise_to_rupees(settlement.amount_paise)} "
            f"from {settlement.from_user.name}"
        ),
    )

    rows_updated = settlement_repository.transition_pending_with_activity(
        settlement_id=settlement_id,
        new_status=target_status,
        resolved_at=datetime.now(timezone.utc),
        activity=activity,
    )
    if rows_updated == 0:
        raise InvalidStateTransitionError(
            "Settlement has already been resolved"
        )

    return settlement_repository.find_by_id_and_group(settlement_id, group_id)
