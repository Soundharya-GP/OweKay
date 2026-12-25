from urllib.parse import unquote

from app.utils.upi import (
    build_upi_link,
    build_whatsapp_link,
    make_qr_png_base64,
)

PAY_URL = "https://example.com/pay/abc.def.ghi"
UPI_ID = "user4test@okaxis"

def test_build_upi_link_exact_string():
    link = build_upi_link("asha@okaxis", "Asha Sharma", 4670, "SettleUp-Goa Trip")
    assert (
        link
        == "upi://pay?pa=asha@okaxis&pn=Asha%20Sharma&am=46.70&cu=INR&tn=SettleUp-Goa%20Trip"
    )


def test_build_upi_link_1000_paise():
    link = build_upi_link("asha@upi", "Asha", 1000, "Test")
    assert "am=10.00" in link


def test_build_upi_link_1_paisa():
    link = build_upi_link("asha@upi", "Asha", 1, "Test")
    assert "am=0.01" in link


def test_build_upi_link_123456_paise():
    link = build_upi_link("asha@upi", "Asha", 123456, "Test")
    assert "am=1234.56" in link


def test_make_qr_png_base64_is_png():
    result = make_qr_png_base64("upi://pay?pa=asha@upi&am=10.00&cu=INR")
    assert isinstance(result, str)
    assert result.startswith("iVBORw0KGgo")

def get_message(link):
    # keep only the part after "text=", then decode it
    encoded = link.split("?text=", 1)[1]
    return unquote(encoded)


def test_whatsapp_link_prefix():
    link = build_whatsapp_link("Arun", "10.00", "Goa Trip", PAY_URL, UPI_ID)
    assert link.startswith("https://wa.me/?text=")


def test_whatsapp_link_is_encoded():
    link = build_whatsapp_link("Arun", "10.00", "Goa Trip", PAY_URL, UPI_ID)
    encoded = link.split("text=", 1)[1]
    assert " " not in encoded
    assert "&" not in encoded
    assert "@" not in encoded
    assert "?" not in encoded

def test_whatsapp_message_has_pay_url_amount_group():
    link = build_whatsapp_link("Arun", "10.00", "Goa Trip", PAY_URL, UPI_ID)
    message = get_message(link)
    assert PAY_URL in message
    assert "10.00" in message
    assert "Goa Trip" in message


def test_whatsapp_message_has_upi_id():
    link = build_whatsapp_link("Arun", "10.00", "Goa Trip", PAY_URL, UPI_ID)
    message = get_message(link)
    assert UPI_ID in message


def test_whatsapp_message_without_upi_id():
    link = build_whatsapp_link("Arun", "10.00", "Goa Trip", PAY_URL, None)
    message = get_message(link)
    assert "UPI:" not in message        # the UPI label you used in upi.py, e.g. "UPI:"
    assert PAY_URL in message


def test_whatsapp_message_has_no_upi_scheme():
    link = build_whatsapp_link("Arun", "10.00", "Goa Trip", PAY_URL, UPI_ID)
    message = get_message(link)
    assert "upi://" not in message       # the message must NOT contain the raw upi link start
