from flasgger import swag_from
from flask import Blueprint, current_app, render_template

from app.extensions import db
from app.services import group_service, user_service
from app.services.group_service import GroupNotFoundError
from app.services.user_service import UserNotFoundError
from app.utils.money import paise_to_rupees
from app.utils.pay_token import (
    PayLinkExpiredError,
    PayLinkInvalidError,
    load_pay_token,
)
from app.utils.upi import build_upi_link, make_qr_png_base64

pay_bp = Blueprint("pay", __name__)


@pay_bp.route("/pay/<token>", methods=["GET"])
@swag_from("../apidocs/pay_page.yml")
def pay_page(token):
    try:
        payload = load_pay_token(
            token,
            secret=current_app.config["SECRET_KEY"],
            max_age=current_app.config["PAY_LINK_MAX_AGE"],
        )
    except PayLinkExpiredError:
        return (
            render_template(
                "pay_error.html",
                title="Payment link expired",
                message="This payment link has expired. Ask for a fresh settle-up link.",
            ),
            400,
        )
    except PayLinkInvalidError:
        return (
            render_template(
                "pay_error.html",
                title="Invalid payment link",
                message="This payment link is invalid or was modified.",
            ),
            400,
        )

    to_user_id = payload.get("to_user_id")
    group_id = payload.get("group_id")
    amount_paise = payload.get("amount_paise")

    if (
        isinstance(to_user_id, bool)
        or not isinstance(to_user_id, int)
        or isinstance(group_id, bool)
        or not isinstance(group_id, int)
        or isinstance(amount_paise, bool)
        or not isinstance(amount_paise, int)
        or amount_paise <= 0
    ):
        return (
            render_template(
                "pay_error.html",
                title="Invalid payment link",
                message="This payment link is missing required details.",
            ),
            400,
        )

    try:
        receiver = user_service.get_user(to_user_id)
        group = group_service.get_group(group_id)
    except (UserNotFoundError, GroupNotFoundError):
        return (
            render_template(
                "pay_error.html",
                title="Payment link not found",
                message="This user or group no longer exists.",
            ),
            404,
        )
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Unexpected error rendering /pay/%s", token)
        return (
            render_template(
                "pay_error.html",
                title="Payment link unavailable",
                message="Unable to load this payment link right now.",
            ),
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
            amount_rupees=amount_rupees,
            receiver_name=receiver.name,
            group_name=group.name,
            upi_id=upi_id,
            upi_link=upi_link,
            qr_png_base64=qr_png_base64,
        ),
        200,
    )
