from flask import Blueprint, jsonify, request

from app.services import auth_service
from app.services.auth_service import InvalidCredentialsError

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}

    email = data.get("email")
    password = data.get("password")

    if (
        not isinstance(email, str)
        or not email.strip()
        or not isinstance(password, str)
        or not password
    ):
        return jsonify({"error": "email and password are required"}), 400

    try:
        result = auth_service.login_user(email, password)
    except InvalidCredentialsError as err:
        return jsonify({"error": str(err)}), 401

    return jsonify(result), 200
