from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.services import user_service
from app.services.user_service import EmailAlreadyExistsError, UserNotFoundError, PasswordWeakError

user_bp = Blueprint("users", __name__, url_prefix="/api/users")


@user_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    if (
        not isinstance(name, str)
        or not name.strip()
        or not isinstance(email, str)
        or not email.strip()
        or not isinstance(password, str)
        or not password
    ):
        return jsonify({"error": "name, email, and password are required"}), 400

    try:
        user = user_service.register_user(
            name.strip(), email.strip().lower(), password
        )
    except EmailAlreadyExistsError as err:
        return jsonify({"error": str(err)}), 409
    except PasswordWeakError as err:
        return jsonify({"error": str(err)}), 400

    return jsonify(user.to_dict()), 201


@user_bp.route("", methods=["GET"])
@jwt_required()
def list_users():
    users = user_service.get_all_users()
    return jsonify([user.to_dict() for user in users]), 200


@user_bp.route("/<int:user_id>", methods=["GET"])
@jwt_required()
def get_user(user_id):
    try:
        user = user_service.get_user(user_id)
    except UserNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify(user.to_dict()), 200
