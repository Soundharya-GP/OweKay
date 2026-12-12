from sqlalchemy.exc import IntegrityError

from app.models.activity import Activity
from app.models.settlement import Settlement
from app.repositories import settlement_repository
from app.services import group_service
from app.services.group_service import GroupNotFoundError
from app.utils.money import paise_to_rupees


class InvalidSettlementError(Exception):
    pass


class IdempotencyConflictError(Exception):
    pass


def _matches_request(existing, group_id, from_user_id, to_user_id, amount_paise):
    return (
        existing.group_id == group_id
        and existing.from_user_id == from_user_id
        and existing.to_user_id == to_user_id
        and existing.amount_paise == amount_paise
    )


def _resolve_existing(existing, group_id, from_user_id, to_user_id, amount_paise):
    if _matches_request(existing, group_id, from_user_id, to_user_id, amount_paise):
        return existing, False
    raise IdempotencyConflictError(
        "Idempotency-Key already used with a different request"
    )


def record_settlement(
    group_id, from_user_id, to_user_id, amount_paise, idempotency_key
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

    if isinstance(amount_paise, bool) or not isinstance(amount_paise, int) or amount_paise <= 0:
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
            existing, group_id, from_user_id, to_user_id, amount_paise
        )

    settlement = Settlement(
        group_id=group_id,
        from_user_id=from_user_id,
        to_user_id=to_user_id,
        amount_paise=amount_paise,
        idempotency_key=key,
    )
    activity = Activity(
        group_id=group_id,
        user_id=from_user_id,
        message=(
            f"{member_names[from_user_id]} settled "
            f"₹{paise_to_rupees(amount_paise)} with {member_names[to_user_id]}"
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
                existing, group_id, from_user_id, to_user_id, amount_paise
            )
        raise
