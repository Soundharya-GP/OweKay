from flask import jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from app.extensions import db, jwt
from app.services.auth_service import InvalidCredentialsError
from app.services.expense_service import (
    InvalidAmountError,
    InvalidSplitError,
    InvalidSplitTypeError,
    PayerNotMemberError,
)
from app.services.group_service import AlreadyMemberError, GroupNotFoundError
from app.services.settlement_service import (
    IdempotencyConflictError,
    InvalidSettlementError,
    InvalidStateTransitionError,
    NotSettlementReceiverError,
    SettlementNotFoundError,
)
from app.services.user_service import (
    EmailAlreadyExistsError,
    PasswordWeakError,
    UserNotFoundError,
)


class BadRequestError(Exception):
    pass


class NotGroupMemberError(Exception):
    pass


def error_response(message, code):
    return jsonify({"error": message, "code": code}), code


def get_json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadRequestError("Invalid JSON body")
    return data


EXCEPTION_STATUS_CODES = [
    (BadRequestError, 400),
    (InvalidAmountError, 400),
    (InvalidSplitError, 400),
    (InvalidSplitTypeError, 400),
    (PayerNotMemberError, 400),
    (PasswordWeakError, 400),
    (InvalidSettlementError, 400),
    (ValueError, 400),
    (InvalidCredentialsError, 401),
    (NotGroupMemberError, 403),
    (NotSettlementReceiverError, 403),
    (GroupNotFoundError, 404),
    (UserNotFoundError, 404),
    (SettlementNotFoundError, 404),
    (EmailAlreadyExistsError, 409),
    (AlreadyMemberError, 409),
    (IdempotencyConflictError, 409),
    (InvalidStateTransitionError, 409),
]


def register_error_handlers(app):
    for exc_class, status_code in EXCEPTION_STATUS_CODES:
        app.register_error_handler(
            exc_class,
            lambda err, code=status_code: error_response(str(err), code),
        )

    @app.errorhandler(HTTPException)
    def handle_http_exception(err):
        code = err.code or 500
        if request.path.startswith("/api/"):
            if code == 400:
                message = "Bad request"
            elif code == 404:
                message = "Resource not found"
            elif code == 405:
                message = "Method not allowed"
            elif code == 415:
                message = "Unsupported media type"
            else:
                message = err.description or err.name
            return error_response(message, code)

        if (
            request.path.startswith("/apidocs")
            or request.path.startswith("/apispec")
            or request.path.startswith("/flasgger_static")
            or request.path.startswith("/pay")
        ):
            return err

        titles = {
            400: "Invalid request",
            403: "Access denied",
            404: "Page not found",
        }
        return (
            render_template(
                "error.html",
                code=code,
                title=titles.get(code, "Something went wrong"),
                message=err.description or "Unable to complete your request.",
            ),
            code,
        )

    @app.errorhandler(Exception)
    def handle_unexpected_exception(err):
        db.session.rollback()
        app.logger.exception("Unhandled exception: %s", err)
        if request.path.startswith("/pay"):
            return (
                render_template(
                    "pay_error.html",
                    title="Payment link unavailable",
                    message="Something went wrong while loading this payment link.",
                ),
                400,
            )
        if request.path.startswith("/api/"):
            return error_response("Internal server error", 500)
        return (
            render_template(
                "error.html",
                code=500,
                title="Something went wrong",
                message="An unexpected error occurred. Please try again later.",
            ),
            500,
        )

    @jwt.unauthorized_loader
    def handle_missing_token(reason):
        return error_response("Missing authorization token", 401)

    @jwt.invalid_token_loader
    def handle_invalid_token(reason):
        return error_response("Invalid authorization token", 401)

    @jwt.expired_token_loader
    def handle_expired_token(jwt_header, jwt_payload):
        return error_response("Token has expired", 401)
