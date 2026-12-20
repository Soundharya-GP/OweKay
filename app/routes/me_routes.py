from flasgger import swag_from
from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required

from app.services import group_service, user_service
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
