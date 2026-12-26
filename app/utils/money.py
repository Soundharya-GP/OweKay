import re

_RUPEES_PATTERN = re.compile(r"^\d+(\.\d{1,2})?$")


def paise_to_rupees(paise):
    sign = "-" if paise < 0 else ""
    rupees, rem = divmod(abs(paise), 100)
    return f"{sign}{rupees}.{rem:02d}"


def parse_rupees_to_paise(text: str) -> int:
    if not isinstance(text, str):
        raise ValueError("Amount must be text like 120 or 120.50")
    clean = text.strip()
    if not _RUPEES_PATTERN.match(clean):
        raise ValueError("Enter a valid amount like 120 or 120.50")
    if "." in clean:
        rupees_str, paise_str = clean.split(".")
        paise_str = paise_str.ljust(2, "0")
    else:
        rupees_str, paise_str = clean, "00"
    return int(rupees_str) * 100 + int(paise_str)


def format_inr(paise: int) -> str:
    """Format integer paise as Indian Rupees with Indian digit grouping.

    Examples:
        0 -> "₹0.00"
        5 -> "₹0.05"
        100000 -> "₹1,000.00"
        12345678 -> "₹1,23,456.78"
        1234567890 -> "₹1,23,45,678.90"
        -15000 -> "-₹150.00"
    """
    negative = paise < 0
    paise = abs(paise)

    rupees, paise_part = divmod(paise, 100)
    paise_str = f"{paise_part:02d}"

    s = str(rupees)
    if len(s) <= 3:
        grouped = s
    else:
        last_three = s[-3:]          # last 3 digits
        rest = s[:-3]                # everything before them
        groups = []
        while rest:                   # keeps going while rest is not empty
            groups.insert(0, rest[-2:])   # take the last 2 digits, put them at the FRONT
            rest = rest[:-2]              # cut those 2 digits off
        grouped = ",".join(groups) + "," + last_three

    sign = "-" if negative else ""
    return sign + "₹" + grouped + "." + paise_str