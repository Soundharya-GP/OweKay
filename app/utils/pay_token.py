from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

SALT = "settleup-pay-link"


class PayLinkInvalidError(Exception):
    pass


class PayLinkExpiredError(Exception):
    pass


def make_pay_token(data: dict, secret: str) -> str:
    serializer = URLSafeTimedSerializer(secret, salt=SALT)
    return serializer.dumps(data)


def load_pay_token(token: str, secret: str, max_age: int) -> dict:
    serializer = URLSafeTimedSerializer(secret, salt=SALT)
    try:
        data = serializer.loads(token, max_age=max_age)
    except SignatureExpired as err:
        raise PayLinkExpiredError("This payment link has expired.") from err
    except BadSignature as err:
        raise PayLinkInvalidError("This payment link is invalid.") from err

    if not isinstance(data, dict):
        raise PayLinkInvalidError("This payment link is invalid.")

    return data
