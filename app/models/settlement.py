from datetime import datetime, timezone

from app.extensions import db
from app.utils.money import paise_to_rupees


class Settlement(db.Model):
    __tablename__ = "settlements"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    group_id = db.Column(
        db.Integer, db.ForeignKey("expense_groups.id"), nullable=False
    )
    from_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False
    )
    to_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False
    )
    amount_paise = db.Column(db.Integer, nullable=False)
    idempotency_key = db.Column(db.String(64), unique=True, nullable=False)
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self):
        return {
            "id": self.id,
            "group_id": self.group_id,
            "from_user_id": self.from_user_id,
            "to_user_id": self.to_user_id,
            "amount_paise": self.amount_paise,
            "amount_rupees": paise_to_rupees(self.amount_paise),
            "idempotency_key": self.idempotency_key,
            "created_at": (
                self.created_at.isoformat() if self.created_at else None
            ),
        }
