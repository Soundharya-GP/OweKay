from urllib.parse import unquote

from app.utils.upi import (
    build_upi_link,
    build_whatsapp_link,
    make_qr_png_base64,
)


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


def test_build_whatsapp_link_with_upi():
    upi_link = "upi://pay?pa=asha@okaxis&pn=Asha&am=46.70&cu=INR&tn=SettleUp-Goa"
    link = build_whatsapp_link("Ravi", "46.70", "Goa", upi_link)

    assert link.startswith("https://wa.me/?text=")
    encoded_text = link.split("?text=", 1)[1]
    assert " " not in encoded_text
    assert "&" not in encoded_text

    decoded_text = unquote(encoded_text)
    assert "46.70" in decoded_text
    assert upi_link in decoded_text


def test_build_whatsapp_link_without_upi():
    link = build_whatsapp_link("Ravi", "46.70", "Goa", None)

    assert link.startswith("https://wa.me/?text=")
    encoded_text = link.split("?text=", 1)[1]
    assert " " not in encoded_text
    assert "&" not in encoded_text

    decoded_text = unquote(encoded_text)
    assert "46.70" in decoded_text
