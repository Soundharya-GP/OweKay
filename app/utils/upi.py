import base64
import io
from urllib.parse import quote, urlencode


import qrcode

from app.utils.money import paise_to_rupees


def build_upi_link(upi_id, name, amount_paise, note):
    params = {
        "pa": upi_id,
        "pn": name,
        "am": paise_to_rupees(amount_paise),
        "cu": "INR",
        "tn": note,
    }
    query = urlencode(params, quote_via=quote, safe="@")
    return f"upi://pay?{query}"


def make_qr_png_base64(text):
    qr_image = qrcode.make(text)
    buffer = io.BytesIO()
    qr_image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def build_whatsapp_link(debtor_name, amount_rupees, group_name, upi_link):
 
    if upi_link is None:
        # receiver has no UPI id -> message without a link
        message = f"Hi {debtor_name}, you owe ₹{amount_rupees} for {group_name}. Pay via any UPI app"
    else:
        # message ending with the UPI link
        message = f"Hi {debtor_name}, you owe ₹{amount_rupees} for {group_name}. Pay here: {upi_link}"

    encoded = quote(message, safe="")

    return "https://wa.me/?text=" + encoded