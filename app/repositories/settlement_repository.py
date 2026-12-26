from sqlalchemy import func, or_

from app.extensions import db
from app.models.settlement import Settlement
from app.services.settlement_states import CONFIRMED, PENDING


def find_by_idempotency_key(idempotency_key):
    return Settlement.query.filter_by(idempotency_key=idempotency_key).first()


def find_by_idempotency_prefix(key_prefix):
    return (
        Settlement.query.filter(
            Settlement.idempotency_key.like(f"{key_prefix}:%")
        )
        .order_by(Settlement.id.asc())
        .all()
    )


def find_by_batch_id(batch_id):
    return (
        Settlement.query.filter_by(batch_id=batch_id)
        .order_by(Settlement.id.asc())
        .all()
    )


def find_pending_batches_for_user(user_id):
    return (
        Settlement.query.filter(
            Settlement.batch_id.isnot(None),
            Settlement.status == PENDING,
            or_(
                Settlement.from_user_id == user_id,
                Settlement.to_user_id == user_id,
            ),
        )
        .order_by(Settlement.created_at.desc(), Settlement.id.asc())
        .all()
    )


def find_pending_between_users_in_groups(user_a_id, user_b_id, group_ids):
    if not group_ids:
        return []
    return Settlement.query.filter(
        Settlement.group_id.in_(group_ids),
        Settlement.status == PENDING,
        or_(
            (Settlement.from_user_id == user_a_id)
            & (Settlement.to_user_id == user_b_id),
            (Settlement.from_user_id == user_b_id)
            & (Settlement.to_user_id == user_a_id),
        ),
    ).all()


def find_by_id_and_group(settlement_id, group_id):
    return Settlement.query.filter_by(id=settlement_id, group_id=group_id).first()


def find_by_group(group_id, status=None):
    query = Settlement.query.filter_by(group_id=group_id)
    if status is not None:
        query = query.filter_by(status=status)
    return query.order_by(Settlement.created_at.desc(), Settlement.id.desc()).all()


def add_settlement_with_activity(settlement, activity):
    try:
        db.session.add(settlement)
        db.session.add(activity)
        db.session.commit()
        return settlement
    except Exception:
        db.session.rollback()
        raise


def add_batch_with_activities(settlements, activities):
    try:
        for settlement in settlements:
            db.session.add(settlement)
        for activity in activities:
            db.session.add(activity)
        db.session.commit()
        return settlements
    except Exception:
        db.session.rollback()
        raise


def transition_batch_with_activities(
    batch_id, new_status, resolved_at, expected_count, activities
):
    try:
        rows_updated = (
            db.session.query(Settlement)
            .filter(
                Settlement.batch_id == batch_id,
                Settlement.status == PENDING,
            )
            .update(
                {"status": new_status, "resolved_at": resolved_at},
                synchronize_session="fetch",
            )
        )
        if rows_updated != expected_count:
            db.session.rollback()
            return 0

        for activity in activities:
            db.session.add(activity)
        db.session.commit()
        return rows_updated
    except Exception:
        db.session.rollback()
        raise


def transition_pending_with_activity(settlement_id, new_status, resolved_at, activity):
    try:
        rows_updated = (
            db.session.query(Settlement)
            .filter(
                Settlement.id == settlement_id,
                Settlement.status == PENDING,
            )
            .update(
                {"status": new_status, "resolved_at": resolved_at},
                synchronize_session="fetch",
            )
        )
        if rows_updated == 0:
            db.session.rollback()
            return 0

        db.session.add(activity)
        db.session.commit()
        return rows_updated
    except Exception:
        db.session.rollback()
        raise


def _sum_sent_by_status(group_id, status):
    rows = (
        db.session.query(
            Settlement.from_user_id,
            func.sum(Settlement.amount_paise).label("total_sent"),
        )
        .filter(Settlement.group_id == group_id, Settlement.status == status)
        .group_by(Settlement.from_user_id)
        .all()
    )
    return {row.from_user_id: int(row.total_sent) for row in rows}


def _sum_received_by_status(group_id, status):
    rows = (
        db.session.query(
            Settlement.to_user_id,
            func.sum(Settlement.amount_paise).label("total_received"),
        )
        .filter(Settlement.group_id == group_id, Settlement.status == status)
        .group_by(Settlement.to_user_id)
        .all()
    )
    return {row.to_user_id: int(row.total_received) for row in rows}


def get_total_sent_by_group(group_id):
    return _sum_sent_by_status(group_id, CONFIRMED)


def get_total_received_by_group(group_id):
    return _sum_received_by_status(group_id, CONFIRMED)


def get_pending_sent_by_group(group_id):
    return _sum_sent_by_status(group_id, PENDING)


def get_pending_received_by_group(group_id):
    return _sum_received_by_status(group_id, PENDING)


def get_pairwise_settlements_by_group(group_id):
    return (
        db.session.query(
            Settlement.from_user_id,
            Settlement.to_user_id,
            Settlement.amount_paise,
        )
        .filter(Settlement.group_id == group_id, Settlement.status == CONFIRMED)
        .all()
    )
