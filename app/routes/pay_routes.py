import hashlib

from flasgger import swag_from
from flask import Blueprint, current_app, render_template, request

from app.extensions import db
from app.repositories import settlement_repository
from app.services import group_service, settlement_service, user_service
from app.services.group_service import GroupNotFoundError
from app.services.settlement_service import InvalidSettlementError
from app.services.settlement_states import CONFIRMED, REJECTED
from app.services.user_service import UserNotFoundError
from app.utils.money import paise_to_rupees
from app.utils.pay_token import (
    PayLinkExpiredError,
    PayLinkInvalidError,
    load_pay_token,
)
from app.utils.upi import build_upi_link, make_qr_png_base64

pay_bp = Blueprint("pay", __name__)


def _render_pay_error(title, message, status_code):
    return (
        render_template("pay_error.html", title=title, message=message),
        status_code,
    )


def _load_and_validate_token(token):
    try:
        payload = load_pay_token(
            token,
            secret=current_app.config["SECRET_KEY"],
            max_age=current_app.config["PAY_LINK_MAX_AGE"],
        )
    except PayLinkExpiredError:
        return None, _render_pay_error(
            "Payment link expired",
            "This payment link has expired. Ask for a fresh settle-up link.",
            400,
        )
    except PayLinkInvalidError:
        return None, _render_pay_error(
            "Invalid payment link",
            "This payment link is invalid or was modified.",
            400,
        )

    to_user_id = payload.get("to_user_id")
    from_user_id = payload.get("from_user_id")
    group_id = payload.get("group_id")
    amount_paise = payload.get("amount_paise")

    if (
        isinstance(to_user_id, bool)
        or not isinstance(to_user_id, int)
        or isinstance(from_user_id, bool)
        or not isinstance(from_user_id, int)
        or isinstance(group_id, bool)
        or not isinstance(group_id, int)
        or isinstance(amount_paise, bool)
        or not isinstance(amount_paise, int)
        or amount_paise <= 0
    ):
        return None, _render_pay_error(
            "Invalid payment link",
            "This payment link is missing required details.",
            400,
        )

    return payload, None


@pay_bp.route("/pay/<token>", methods=["GET"])
@swag_from("../apidocs/pay_page.yml")
def pay_page(token):
    payload, err_response = _load_and_validate_token(token)
    if err_response is not None:
        return err_response

    to_user_id = payload["to_user_id"]
    group_id = payload["group_id"]
    amount_paise = payload["amount_paise"]

    try:
        receiver = user_service.get_user(to_user_id)
        group = group_service.get_group(group_id)
    except (UserNotFoundError, GroupNotFoundError):
        return _render_pay_error(
            "Payment link not found",
            "This user or group no longer exists.",
            404,
        )
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Unexpected error rendering /pay/%s", token)
        return _render_pay_error(
            "Payment link unavailable",
            "Unable to load this payment link right now.",
            400,
        )

    amount_rupees = paise_to_rupees(amount_paise)
    upi_id = receiver.upi_id
    if upi_id:
        note = f"SettleUp-{group.name}"
        upi_link = build_upi_link(upi_id, receiver.name, amount_paise, note)
        qr_png_base64 = make_qr_png_base64(upi_link)
    else:
        upi_link = None
        qr_png_base64 = None

    return (
        render_template(
            "pay.html",
            token=token,
            amount_rupees=amount_rupees,
            receiver_name=receiver.name,
            group_name=group.name,
            upi_id=upi_id,
            upi_link=upi_link,
            qr_png_base64=qr_png_base64,
        ),
        200,
    )


@pay_bp.route("/pay/<token>/paid", methods=["POST"])
@swag_from("../apidocs/pay_paid.yml")
def mark_paid(token):
    payload, err_response = _load_and_validate_token(token)
    if err_response is not None:
        return err_response

    to_user_id = payload["to_user_id"]
    from_user_id = payload["from_user_id"]
    group_id = payload["group_id"]
    amount_paise = payload["amount_paise"]

    try:
        receiver = user_service.get_user(to_user_id)
        group_service.get_group(group_id)
    except (UserNotFoundError, GroupNotFoundError):
        return _render_pay_error(
            "Payment link not found",
            "This user or group no longer exists.",
            404,
        )
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Unexpected error loading /pay/%s/paid", token)
        return _render_pay_error(
            "Payment link unavailable",
            "Unable to process this payment link right now.",
            400,
        )

    raw_utr = request.form.get("utr_ref")
    idempotency_key = (
        "pay-" + hashlib.sha256(token.encode("utf-8")).hexdigest()
    )[:64]

    try:
        existing = settlement_repository.find_by_idempotency_key(idempotency_key)
        if existing is not None:
            settlement = existing
        else:
            settlement, _ = settlement_service.record_settlement(
                group_id=group_id,
                from_user_id=from_user_id,
                to_user_id=to_user_id,
                amount_paise=amount_paise,
                idempotency_key=idempotency_key,
                utr_ref=raw_utr,
            )
    except InvalidSettlementError as err:
        return _render_pay_error("Invalid payment details", str(err), 400)
    except (GroupNotFoundError, UserNotFoundError):
        return _render_pay_error(
            "Payment link not found",
            "This user or group no longer exists.",
            404,
        )
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Unexpected error recording /pay/%s/paid", token)
        return _render_pay_error(
            "Payment link unavailable",
            "Unable to record this payment right now.",
            400,
        )

    if settlement.status == CONFIRMED:
        headline = f"Confirmed by {receiver.name}"
        detail = f"₹{settlement.to_dict()['amount_rupees']} has already been confirmed."
    elif settlement.status == REJECTED:
        headline = f"Rejected by {receiver.name}"
        detail = f"{receiver.name} marked this ₹{settlement.to_dict()['amount_rupees']} payment as rejected."
    else:
        headline = f"Marked as paid — waiting for {receiver.name} to confirm"
        detail = f"Recorded ₹{settlement.to_dict()['amount_rupees']} as pending confirmation."

    return (
        render_template(
            "pay_paid.html",
            headline=headline,
            detail=detail,
            receiver_name=receiver.name,
            utr_ref=settlement.utr_ref,
        ),
        200,
    )
