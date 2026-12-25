from flasgger import swag_from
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
from app.services.settlement_states import CONFIRMED, REJECTED
from app.utils.auth import get_current_user_id, require_group_member
from app.utils.errors import BadRequestError, get_json_body

group_bp = Blueprint("groups", __name__, url_prefix="/api/groups")


@group_bp.route("", methods=["POST"])
@jwt_required()
@swag_from("../apidocs/groups_create.yml")
def create_group():
    data = get_json_body()
    current_user_id = get_current_user_id()

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise BadRequestError("name is required")

    if "created_by" in data and data["created_by"] is not None:
        created_by = data["created_by"]
        if (
            isinstance(created_by, bool)
            or not isinstance(created_by, int)
            or created_by != current_user_id
        ):
            raise BadRequestError(
                "created_by does not match the authenticated user"
            )

    group = group_service.create_group(name, current_user_id)
    return jsonify(group.to_dict()), 201


@group_bp.route("/<int:group_id>", methods=["GET"])
@require_group_member
@swag_from("../apidocs/groups_get.yml")
def get_group(group_id):
    group = group_service.get_group(group_id)
    return jsonify(group.to_dict()), 200


@group_bp.route("/<int:group_id>/members", methods=["POST"])
@require_group_member
@swag_from("../apidocs/groups_add_member.yml")
def add_member(group_id):
    data = get_json_body()
    user_id = data.get("user_id")

    if isinstance(user_id, bool) or not isinstance(user_id, int):
        raise BadRequestError("user_id (integer) is required")

    member = group_service.add_member(group_id, user_id)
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
@swag_from("../apidocs/groups_balances.yml")
def get_group_balances(group_id):
    result = balance_service.get_group_balances(group_id)
    return jsonify(result), 200


@group_bp.route("/<int:group_id>/activity", methods=["GET"])
@require_group_member
@swag_from("../apidocs/groups_activity.yml")
def get_group_activity(group_id):
    raw_limit = request.args.get("limit")
    if raw_limit is None:
        limit = 20
    else:
        try:
            limit = int(raw_limit)
        except ValueError:
            raise BadRequestError("limit must be an integer between 1 and 100")
        if limit < 1 or limit > 100:
            raise BadRequestError("limit must be an integer between 1 and 100")

    activities = activity_service.get_group_activity(group_id, limit=limit)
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
@swag_from("../apidocs/groups_summary.yml")
def get_group_summary(group_id):
    summary = expense_service.get_group_summary(group_id)
    return jsonify(summary), 200


@group_bp.route("/<int:group_id>/settle-up", methods=["GET"])
@require_group_member
@swag_from("../apidocs/groups_settle_up.yml")
def get_group_settle_up(group_id):
    plan = settle_up_service.get_settle_up_plan(group_id)
    return jsonify(plan), 200


@group_bp.route("/<int:group_id>/settlements", methods=["POST"])
@require_group_member
@swag_from("../apidocs/groups_settlements.yml")
def record_settlement(group_id):
    idempotency_key = request.headers.get("Idempotency-Key", "").strip()
    if not idempotency_key or len(idempotency_key) > 64:
        raise BadRequestError("Idempotency-Key header is required (max 64 chars)")

    data = get_json_body()
    current_user_id = get_current_user_id()

    if "from_user_id" in data and data["from_user_id"] is not None:
        from_user_id = data["from_user_id"]
        if (
            isinstance(from_user_id, bool)
            or not isinstance(from_user_id, int)
            or from_user_id != current_user_id
        ):
            raise BadRequestError(
                "from_user_id does not match the authenticated user"
            )

    to_user_id = data.get("to_user_id")
    amount_paise = data.get("amount_paise")

    if (
        isinstance(to_user_id, bool)
        or not isinstance(to_user_id, int)
        or isinstance(amount_paise, bool)
        or not isinstance(amount_paise, int)
    ):
        raise BadRequestError(
            "to_user_id and amount_paise (integers) are required"
        )

    settlement, created = settlement_service.record_settlement(
        group_id=group_id,
        from_user_id=current_user_id,
        to_user_id=to_user_id,
        amount_paise=amount_paise,
        idempotency_key=idempotency_key,
        utr_ref=data.get("utr_ref"),
    )

    status_code = 201 if created else 200
    return (
        jsonify({"created": created, "settlement": settlement.to_dict()}),
        status_code,
    )


@group_bp.route("/<int:group_id>/settlements", methods=["GET"])
@require_group_member
@swag_from("../apidocs/groups_settlements_list.yml")
def list_settlements(group_id):
    status = request.args.get("status")
    settlements = settlement_service.list_settlements(group_id, status=status)
    return jsonify([s.to_dict() for s in settlements]), 200


@group_bp.route(
    "/<int:group_id>/settlements/<int:settlement_id>/confirm",
    methods=["POST"],
)
@require_group_member
@swag_from("../apidocs/groups_settlements_confirm.yml")
def confirm_settlement(group_id, settlement_id):
    settlement = settlement_service.resolve_settlement(
        group_id=group_id,
        settlement_id=settlement_id,
        actor_user_id=get_current_user_id(),
        target_status=CONFIRMED,
    )
    return jsonify(settlement.to_dict()), 200


@group_bp.route(
    "/<int:group_id>/settlements/<int:settlement_id>/reject",
    methods=["POST"],
)
@require_group_member
@swag_from("../apidocs/groups_settlements_reject.yml")
def reject_settlement(group_id, settlement_id):
    settlement = settlement_service.resolve_settlement(
        group_id=group_id,
        settlement_id=settlement_id,
        actor_user_id=get_current_user_id(),
        target_status=REJECTED,
    )
    return jsonify(settlement.to_dict()), 200
