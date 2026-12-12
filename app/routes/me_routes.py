from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required

from app.services import group_service, user_service
from app.services.user_service import UserNotFoundError
from app.utils.auth import get_current_user_id

me_bp = Blueprint("me", __name__, url_prefix="/api/me")


@me_bp.route("", methods=["GET"])
@jwt_required()
def get_me():
    user_id = get_current_user_id()
    try:
        user = user_service.get_user(user_id)
    except UserNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return (
        jsonify(
            {
                "id": user.id,
                "name": user.name,
                "email": user.email,
            }
        ),
        200,
    )


@me_bp.route("/groups", methods=["GET"])
@jwt_required()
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
