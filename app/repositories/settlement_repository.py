from sqlalchemy import func

from app.extensions import db
from app.models.settlement import Settlement


def find_by_idempotency_key(idempotency_key):
    return Settlement.query.filter_by(idempotency_key=idempotency_key).first()


def add_settlement_with_activity(settlement, activity):
    try:
        db.session.add(settlement)
        db.session.add(activity)
        db.session.commit()
        return settlement
    except Exception:
        db.session.rollback()
        raise


def get_total_sent_by_group(group_id):
    rows = (
        db.session.query(
            Settlement.from_user_id,
            func.sum(Settlement.amount_paise).label("total_sent"),
        )
        .filter(Settlement.group_id == group_id)
        .group_by(Settlement.from_user_id)
        .all()
    )
    return {row.from_user_id: int(row.total_sent) for row in rows}


def get_total_received_by_group(group_id):
    rows = (
        db.session.query(
            Settlement.to_user_id,
            func.sum(Settlement.amount_paise).label("total_received"),
        )
        .filter(Settlement.group_id == group_id)
        .group_by(Settlement.to_user_id)
        .all()
    )
    return {row.to_user_id: int(row.total_received) for row in rows}


def get_pairwise_settlements_by_group(group_id):
    return (
        db.session.query(
            Settlement.from_user_id,
            Settlement.to_user_id,
            Settlement.amount_paise,
        )
        .filter(Settlement.group_id == group_id)
        .all()
    )
