from datetime import datetime, timedelta, timezone

import jwt
import pytest
from jwt.exceptions import InvalidTokenError

from app.core.config import settings
from app.core.tokens import create_access_token, decode_access_token


def test_create_access_token() -> None:
    token = create_access_token("123")

    assert isinstance(token, str)

    payload = decode_access_token(token)

    assert payload["sub"] == "123"
    assert payload["type"] == "access"

    assert (
        payload["exp"] - payload["iat"]
        == settings.access_token_expire_minutes * 60
    )


def test_decode_expired_token() -> None:
    now = datetime.now(timezone.utc)

    payload = {
        "sub": "123",
        "iat": now - timedelta(minutes=20),
        "exp": now - timedelta(minutes=10),
        "type": "access"
    }

    token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_decode_wrong_token_type() -> None:
    now = datetime.now(timezone.utc)

    payload = {
        "sub": "123",
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "type": "refresh"
    }

    token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_decode_invalid_signature() -> None:
    token = create_access_token("123")

    tampered_token = jwt.encode(
        {"sub": "456"},
        "wrong-secret-key" * 4,
        algorithm="HS256"
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(tampered_token)
