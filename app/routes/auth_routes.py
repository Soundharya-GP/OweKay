from flasgger import swag_from
from flask import Blueprint, jsonify

from app.services import auth_service
from app.utils.errors import BadRequestError, get_json_body

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/login", methods=["POST"])
@swag_from("../apidocs/auth_login.yml")
def login():
    data = get_json_body()

    email = data.get("email")
    password = data.get("password")

    if (
        not isinstance(email, str)
        or not email.strip()
        or not isinstance(password, str)
        or not password
    ):
        raise BadRequestError("email and password are required")

    result = auth_service.login_user(email, password)
    return jsonify(result), 200
