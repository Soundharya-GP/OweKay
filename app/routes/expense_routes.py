from flasgger import swag_from
from flask import Blueprint, jsonify

from app.services import expense_service
from app.utils.auth import get_current_user_id, require_group_member
from app.utils.errors import BadRequestError, get_json_body

expense_bp = Blueprint("expenses", __name__, url_prefix="/api/groups")


@expense_bp.route("/<int:group_id>/expenses", methods=["POST"])
@require_group_member
@swag_from("../apidocs/expenses_add.yml")
def add_expense(group_id):
    data = get_json_body()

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
        raise BadRequestError(
            "description and amount_paise (integer) are required, and paid_by must be an integer if provided"
        )

    expense = expense_service.add_expense(
        group_id=group_id,
        paid_by=paid_by,
        description=description.strip(),
        amount_paise=amount_paise,
        category=category,
        split_type=split_type,
        splits=splits,
    )
    return jsonify(expense.to_dict()), 201


@expense_bp.route("/<int:group_id>/expenses", methods=["GET"])
@require_group_member
@swag_from("../apidocs/expenses_list.yml")
def list_group_expenses(group_id):
    expenses = expense_service.get_group_expenses(group_id)
    return jsonify([expense.to_dict() for expense in expenses]), 200
