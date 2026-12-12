from flask_jwt_extended import create_access_token
from werkzeug.security import check_password_hash

from app.repositories import user_repository


class InvalidCredentialsError(Exception):
    pass


def login_user(email, password):
    clean_email = email.strip().lower()
    user = user_repository.find_by_email(clean_email)

    if user is None or not check_password_hash(user.password_hash, password):
        raise InvalidCredentialsError("Invalid email or password")

    access_token = create_access_token(identity=str(user.id))

    return {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": 3600,
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
        },
    }
