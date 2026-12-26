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
    status = db.Column(db.String(10), nullable=False, default="PENDING")
    utr_ref = db.Column(db.String(30), nullable=True)
    batch_id = db.Column(db.String(36), nullable=True)
    resolved_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    from_user = db.relationship("User", foreign_keys=[from_user_id])
    to_user = db.relationship("User", foreign_keys=[to_user_id])

    def to_dict(self):
        return {
            "id": self.id,
            "group_id": self.group_id,
            "from_user_id": self.from_user_id,
            "to_user_id": self.to_user_id,
            "amount_paise": self.amount_paise,
            "amount_rupees": paise_to_rupees(self.amount_paise),
            "idempotency_key": self.idempotency_key,
            "status": self.status,
            "utr_ref": self.utr_ref,
            "batch_id": self.batch_id,
            "resolved_at": (
                self.resolved_at.isoformat() if self.resolved_at else None
            ),
            "created_at": (
                self.created_at.isoformat() if self.created_at else None
            ),
        }
