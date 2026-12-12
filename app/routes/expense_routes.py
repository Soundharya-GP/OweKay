from flask import Blueprint, jsonify, request

from app.services import expense_service
from app.services.expense_service import (
    GroupNotFoundError,
    InvalidAmountError,
    InvalidSplitError,
    InvalidSplitTypeError,
    PayerNotMemberError,
)
from app.utils.auth import get_current_user_id, require_group_member

expense_bp = Blueprint("expenses", __name__, url_prefix="/api/groups")


@expense_bp.route("/<int:group_id>/expenses", methods=["POST"])
@require_group_member
def add_expense(group_id):
    data = request.get_json(silent=True) or {}

    paid_by = data.get("paid_by")
    if paid_by is None:
        paid_by = get_current_user_id()

    description = data.get("description")
    amount_paise = data.get("amount_paise")
    category = data.get("category") or "other"
    split_type = data.get("split_type") or "equal"
    splits = data.get("splits")

    if (
        isinstance(paid_by, bool)
        or not isinstance(paid_by, int)
        or not isinstance(description, str)
        or not description.strip()
        or isinstance(amount_paise, bool)
        or not isinstance(amount_paise, int)
    ):
        return (
            jsonify(
                {
                    "error": "description and amount_paise (integer) are required, and paid_by must be an integer if provided"
                }
            ),
            400,
        )

    try:
        expense = expense_service.add_expense(
            group_id=group_id,
            paid_by=paid_by,
            description=description.strip(),
            amount_paise=amount_paise,
            category=category,
            split_type=split_type,
            splits=splits,
        )
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404
    except (
        PayerNotMemberError,
        InvalidSplitTypeError,
        InvalidSplitError,
    ) as err:
        return jsonify({"error": str(err)}), 400
    except InvalidAmountError as err:
        return jsonify({"error": str(err)}), 400

    return jsonify(expense.to_dict()), 201


@expense_bp.route("/<int:group_id>/expenses", methods=["GET"])
@require_group_member
def list_group_expenses(group_id):
    try:
        expenses = expense_service.get_group_expenses(group_id)
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify([expense.to_dict() for expense in expenses]), 200
