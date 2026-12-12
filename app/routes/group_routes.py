from flask import Blueprint, jsonify, request

from app.services import (
    activity_service,
    balance_service,
    expense_service,
    group_service,
    settle_up_service,
)
from app.services.group_service import (
    AlreadyMemberError,
    GroupNotFoundError,
    UserNotFoundError,
)

group_bp = Blueprint("groups", __name__, url_prefix="/api/groups")


@group_bp.route("", methods=["POST"])
def create_group():
    data = request.get_json(silent=True) or {}

    name = data.get("name")
    created_by = data.get("created_by")

    if (
        not isinstance(name, str)
        or not name.strip()
        or isinstance(created_by, bool)
        or not isinstance(created_by, int)
    ):
        return jsonify({"error": "name and created_by (integer) are required"}), 400

    try:
        group = group_service.create_group(name, created_by)
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except UserNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(group.to_dict()), 201


@group_bp.route("/<int:group_id>", methods=["GET"])
def get_group(group_id):
    try:
        group = group_service.get_group(group_id)
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(group.to_dict()), 200


@group_bp.route("/<int:group_id>/members", methods=["POST"])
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
def get_group_balances(group_id):
    try:
        result = balance_service.get_group_balances(group_id)
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(result), 200


@group_bp.route("/<int:group_id>/activity", methods=["GET"])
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
def get_group_summary(group_id):
    try:
        summary = expense_service.get_group_summary(group_id)
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(summary), 200


@group_bp.route("/<int:group_id>/settle-up", methods=["GET"])
def get_group_settle_up(group_id):
    try:
        plan = settle_up_service.get_settle_up_plan(group_id)
    except GroupNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(plan), 200
