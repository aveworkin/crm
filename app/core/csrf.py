import hashlib
import hmac
import secrets

from app.core.config import settings


def _sign_csrf_token(
    refresh_token: str,
    nonce: str
) -> str:
    message = f"{refresh_token}.{nonce}".encode("utf-8")

    return hmac.new(
        settings.csrf_secret_key.encode("utf-8"),
        message,
        hashlib.sha256
    ).hexdigest()


def create_csrf_token(refresh_token: str) -> str:
    nonce = secrets.token_urlsafe(32)

    signature = _sign_csrf_token(
        refresh_token,
        nonce
    )

    return f"{nonce}.{signature}"


def verify_csrf_token(
    refresh_token: str | None,
    csrf_cookie: str | None,
    csrf_header: str | None
) -> bool:

    if not refresh_token or not csrf_cookie or not csrf_header:
        return False

    if len(refresh_token) > 512 or len(csrf_cookie) > 256:
        return False

    if not hmac.compare_digest(
        csrf_cookie.encode("utf-8"),
        csrf_header.encode("utf-8")
    ):
        return False

    try:
        nonce, signature = csrf_cookie.rsplit(".", 1)
    except ValueError:
        return False

    if not nonce or len(signature) != 64:
        return False

    expected_signature = _sign_csrf_token(
        refresh_token,
        nonce
    )

    return hmac.compare_digest(
        signature.encode("utf-8"),
        expected_signature.encode("utf-8")
    )
