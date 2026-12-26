from flasgger import swag_from
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.services import cross_group_service, group_service, user_service
from app.services.settlement_states import CONFIRMED, REJECTED
from app.utils.auth import get_current_user_id
from app.utils.errors import BadRequestError, get_json_body

me_bp = Blueprint("me", __name__, url_prefix="/api/me")


@me_bp.route("", methods=["GET"])
@jwt_required()
@swag_from("../apidocs/me_get.yml")
def get_me():
    user_id = get_current_user_id()
    user = user_service.get_user(user_id)
    return (
        jsonify(
            {
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "upi_id": user.upi_id,
            }
        ),
        200,
    )


@me_bp.route("", methods=["PATCH"])
@jwt_required()
@swag_from("../apidocs/me_patch.yml")
def update_me():
    data = get_json_body()
    if "upi_id" not in data:
        raise BadRequestError("upi_id is required")

    user_id = get_current_user_id()
    user = user_service.update_upi_id(user_id, data.get("upi_id"))
    return (
        jsonify(
            {
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "upi_id": user.upi_id,
            }
        ),
        200,
    )


@me_bp.route("/groups", methods=["GET"])
@jwt_required()
@swag_from("../apidocs/me_groups.yml")
def get_my_groups():
    user_id = get_current_user_id()
    groups = group_service.get_user_groups(user_id)
    return (
        jsonify(
            [
                {
                    "id": group.id,
                    "name": group.name,
                    "member_count": len(group.members),
                    "created_at": (
                        group.created_at.isoformat()
                        if group.created_at
                        else None
                    ),
                }
                for group in groups
            ]
        ),
        200,
    )


@me_bp.route("/settle-up-all", methods=["GET"])
@jwt_required()
@swag_from("../apidocs/me_settle_up_all_get.yml")
def get_cross_group_settle_up():
    user_id = get_current_user_id()
    summary = cross_group_service.get_cross_group_summary(user_id)
    return jsonify(summary), 200


@me_bp.route("/settle-up-all", methods=["POST"])
@jwt_required()
@swag_from("../apidocs/me_settle_up_all_post.yml")
def post_cross_group_settle_up():
    idempotency_key = request.headers.get("Idempotency-Key", "").strip()
    if not idempotency_key:
        raise BadRequestError("Idempotency-Key header is required")

    data = get_json_body()
    counterparty_user_id = data.get("counterparty_user_id")
    if (
        isinstance(counterparty_user_id, bool)
        or not isinstance(counterparty_user_id, int)
    ):
        raise BadRequestError("counterparty_user_id (integer) is required")

    result = cross_group_service.execute_cross_group_settlement(
        me_id=get_current_user_id(),
        counterparty_user_id=counterparty_user_id,
        idempotency_key=idempotency_key,
    )
    status_code = 201 if result["created"] else 200
    return jsonify(result), status_code


@me_bp.route("/settle-up-all/<batch_id>/confirm", methods=["POST"])
@jwt_required()
@swag_from("../apidocs/me_settle_up_all_confirm.yml")
def confirm_cross_group_batch(batch_id):
    result = cross_group_service.resolve_cross_group_batch(
        me_id=get_current_user_id(),
        batch_id=batch_id,
        target_status=CONFIRMED,
    )
    return jsonify(result), 200


@me_bp.route("/settle-up-all/<batch_id>/reject", methods=["POST"])
@jwt_required()
@swag_from("../apidocs/me_settle_up_all_reject.yml")
def reject_cross_group_batch(batch_id):
    result = cross_group_service.resolve_cross_group_batch(
        me_id=get_current_user_id(),
        batch_id=batch_id,
        target_status=REJECTED,
    )
    return jsonify(result), 200
