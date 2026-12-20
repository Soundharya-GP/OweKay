from flasgger import swag_from
from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required

from app.services import user_service
from app.utils.errors import BadRequestError, get_json_body

user_bp = Blueprint("users", __name__, url_prefix="/api/users")


@user_bp.route("/register", methods=["POST"])
@swag_from("../apidocs/users_register.yml")
def register():
    data = get_json_body()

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
        raise BadRequestError("name, email, and password are required")

    user = user_service.register_user(
        name.strip(), email.strip().lower(), password
    )
    return jsonify(user.to_dict()), 201


@user_bp.route("", methods=["GET"])
@jwt_required()
@swag_from("../apidocs/users_list.yml")
def list_users():
    users = user_service.get_all_users()
    return jsonify([user.to_dict() for user in users]), 200


@user_bp.route("/<int:user_id>", methods=["GET"])
@jwt_required()
@swag_from("../apidocs/users_get.yml")
def get_user(user_id):
    user = user_service.get_user(user_id)
    return jsonify(user.to_dict()), 200
