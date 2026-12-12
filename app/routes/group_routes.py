from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.services import (
    activity_service,
    balance_service,
    expense_service,
    group_service,
    settle_up_service,
    settlement_service,
)
from app.services.group_service import (
    AlreadyMemberError,
    GroupNotFoundError,
    UserNotFoundError,
)
from app.services.settlement_service import (
    IdempotencyConflictError,
    InvalidSettlementError,
)
from app.utils.auth import get_current_user_id, require_group_member

group_bp = Blueprint("groups", __name__, url_prefix="/api/groups")


@group_bp.route("", methods=["POST"])
@jwt_required()
def create_group():
    data = request.get_json(silent=True) or {}
    current_user_id = get_current_user_id()

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "name is required"}), 400

    if "created_by" in data and data["created_by"] is not None:
        created_by = data["created_by"]
        if (
            isinstance(created_by, bool)
            or not isinstance(created_by, int)
            or created_by != current_user_id
        ):
            return (
                jsonify(
                    {
                        "error": "created_by does not match the authenticated user"
                    }
                ),
                400,
            )

    try:
        group = group_service.create_group(name, current_user_id)
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except UserNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(group.to_dict()), 201


@group_bp.route("/<int:group_id>", methods=["GET"])
@require_group_member
def get_group(group_id):
    try:
        group = group_service.get_group(group_id)
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(group.to_dict()), 200


@group_bp.route("/<int:group_id>/members", methods=["POST"])
@require_group_member
def add_member(group_id):
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id")

    if isinstance(user_id, bool) or not isinstance(user_id, int):
        return jsonify({"error": "user_id (integer) is required"}), 400

    try:
        member = group_service.add_member(group_id, user_id)
    except (GroupNotFoundError, UserNotFoundError) as err:
        return jsonify({"error": str(err)}), 404
    except AlreadyMemberError as err:
        return jsonify({"error": str(err)}), 409

    return (
        jsonify(
            {
                "id": member.id,
                "group_id": member.group_id,
                "user_id": member.user_id,
                "joined_at": (
                    member.joined_at.isoformat() if member.joined_at else None
                ),
            }
        ),
        201,
    )


@group_bp.route("/<int:group_id>/balances", methods=["GET"])
@require_group_member
def get_group_balances(group_id):
    try:
        result = balance_service.get_group_balances(group_id)
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(result), 200


@group_bp.route("/<int:group_id>/activity", methods=["GET"])
@require_group_member
def get_group_activity(group_id):
    raw_limit = request.args.get("limit")
    if raw_limit is None:
        limit = 20
    else:
        try:
            limit = int(raw_limit)
        except ValueError:
            return (
                jsonify({"error": "limit must be an integer between 1 and 100"}),
                400,
            )
        if limit < 1 or limit > 100:
            return (
                jsonify({"error": "limit must be an integer between 1 and 100"}),
                400,
            )

    try:
        activities = activity_service.get_group_activity(group_id, limit=limit)
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return (
        jsonify(
            {
                "group_id": group_id,
                "activities": [activity.to_dict() for activity in activities],
            }
        ),
        200,
    )


@group_bp.route("/<int:group_id>/summary", methods=["GET"])
@require_group_member
def get_group_summary(group_id):
    try:
        summary = expense_service.get_group_summary(group_id)
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(summary), 200


@group_bp.route("/<int:group_id>/settle-up", methods=["GET"])
@require_group_member
def get_group_settle_up(group_id):
    try:
        plan = settle_up_service.get_settle_up_plan(group_id)
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(plan), 200


@group_bp.route("/<int:group_id>/settlements", methods=["POST"])
@require_group_member
def record_settlement(group_id):
    idempotency_key = request.headers.get("Idempotency-Key", "").strip()
    if not idempotency_key or len(idempotency_key) > 64:
        return (
            jsonify(
                {"error": "Idempotency-Key header is required (max 64 chars)"}
            ),
            400,
        )

    data = request.get_json(silent=True) or {}
    current_user_id = get_current_user_id()

    if "from_user_id" in data and data["from_user_id"] is not None:
        from_user_id = data["from_user_id"]
        if (
            isinstance(from_user_id, bool)
            or not isinstance(from_user_id, int)
            or from_user_id != current_user_id
        ):
            return (
                jsonify(
                    {
                        "error": "from_user_id does not match the authenticated user"
                    }
                ),
                400,
            )

    to_user_id = data.get("to_user_id")
    amount_paise = data.get("amount_paise")

    if (
        isinstance(to_user_id, bool)
        or not isinstance(to_user_id, int)
        or isinstance(amount_paise, bool)
        or not isinstance(amount_paise, int)
    ):
        return (
            jsonify(
                {"error": "to_user_id and amount_paise (integers) are required"}
            ),
            400,
        )

    try:
        settlement, created = settlement_service.record_settlement(
            group_id=group_id,
            from_user_id=current_user_id,
            to_user_id=to_user_id,
            amount_paise=amount_paise,
            idempotency_key=idempotency_key,
        )
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404
    except InvalidSettlementError as err:
        return jsonify({"error": str(err)}), 400
    except IdempotencyConflictError as err:
        return jsonify({"error": str(err)}), 409

    status_code = 201 if created else 200
    return (
        jsonify({"created": created, "settlement": settlement.to_dict()}),
        status_code,
    )
