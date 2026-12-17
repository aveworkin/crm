from collections.abc import AsyncIterator

import pytest_asyncio
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.tokens import create_access_token, decode_access_token
from app.main import app
from app.schemas.user import UserCreate
from app.services.user import register_user


@pytest_asyncio.fixture
async def auth_client(
    db_session: AsyncSession
) -> AsyncIterator[AsyncClient]:

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session] = override_get_session

    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(
            transport=transport,
            base_url="http://testserver"
        ) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)


async def test_login_returns_access_token(
    auth_client: AsyncClient,
    db_session: AsyncSession
) -> None:
    user = await register_user(
        db_session,
        UserCreate(
            email="login-test@example.com",
            password="StrongPass123!"
        )
    )

    response = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "login-test@example.com",
            "password": "StrongPass123!"
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert data["token_type"] == "bearer"
    assert "access_token" in data

    payload = decode_access_token(data["access_token"])

    assert payload["sub"] == str(user.id)
    assert payload["type"] == "access"

    assert "password" not in data
    assert "password_hash" not in data


async def test_login_returns_401_for_wrong_password(
    auth_client: AsyncClient,
    db_session: AsyncSession
) -> None:
    await register_user(
        db_session,
        UserCreate(
            email="wrong-login@example.com",
            password="StrongPass123!"
        )
    )

    response = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "wrong-login@example.com",
            "password": "WrongPass123!"
        }
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Incorrect email or password"
    }


async def test_login_returns_401_for_unknown_user(
    auth_client: AsyncClient
) -> None:
    response = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "unknown@example.com",
            "password": "StrongPass123!"
        }
    )

    assert response.status_code == 401


async def test_login_returns_422_for_invalid_data(
    auth_client: AsyncClient
) -> None:
    response = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "wrong-email",
            "password": "123"
        }
    )

    assert response.status_code == 422


async def test_me_returns_401_without_token(
    auth_client: AsyncClient
) -> None:
    response = await auth_client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_me_returns_401_with_invalid_token(
    auth_client: AsyncClient
) -> None:
    response = await auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid-token"}
    )

    assert response.status_code == 401


async def test_me_returns_current_user(
    auth_client: AsyncClient,
    db_session: AsyncSession
) -> None:
    user = await register_user(
        db_session,
        UserCreate(
            email="current-user@example.com",
            password="StrongPass123!"
        )
    )

    token = create_access_token(str(user.id))

    response = await auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == user.id
    assert data["email"] == "current-user@example.com"
    assert data["role"] == "user"

    assert "password" not in data
    assert "password_hash" not in data


async def test_login_sets_refresh_cookie_and_stores_only_hash(
    auth_client: AsyncClient,
    db_session: AsyncSession
) -> None:
    from app.core.refresh_tokens import hash_refresh_token
    from app.repositories.refresh_token import get_by_hash
    from app.services.user import register_user

    user = await register_user(
        db_session,
        UserCreate(
            email="cookie-test@example.com",
            password="StrongPass123!"
        )
    )

    response = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "cookie-test@example.com",
            "password": "StrongPass123!"
        }
    )

    assert response.status_code == 200

    raw_token = response.cookies.get("refresh_token")

    assert raw_token is not None

    cookie_header = response.headers["set-cookie"].lower()

    assert "httponly" in cookie_header
    assert "samesite=lax" in cookie_header
    assert "path=/api/v1/auth" in cookie_header

    stored_token = await get_by_hash(
        db_session,
        hash_refresh_token(raw_token)
    )

    assert stored_token is not None
    assert stored_token.user_id == user.id
    assert stored_token.token_hash != raw_token


async def test_logout_revokes_refresh_token_and_clears_cookie(
    auth_client: AsyncClient,
    db_session: AsyncSession
) -> None:
    from app.core.refresh_tokens import hash_refresh_token
    from app.repositories.refresh_token import get_by_hash

    await register_user(
        db_session,
        UserCreate(
            email="logout-test@example.com",
            password="StrongPass123!"
        )
    )

    login_response = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "logout-test@example.com",
            "password": "StrongPass123!"
        }
    )

    assert login_response.status_code == 200

    raw_token = login_response.cookies.get("refresh_token")
    assert raw_token is not None

    stored_token = await get_by_hash(
        db_session,
        hash_refresh_token(raw_token)
    )

    assert stored_token is not None
    assert stored_token.revoked_at is None

    csrf_token = login_response.cookies.get("csrf_token")
    assert csrf_token is not None

    logout_response = await auth_client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": csrf_token}
    )

    assert logout_response.status_code == 204

    await db_session.refresh(stored_token)

    assert stored_token.revoked_at is not None

    cookie_header = logout_response.headers["set-cookie"].lower()

    assert "refresh_token=" in cookie_header
    assert "max-age=0" in cookie_header


async def test_refresh_rotates_tokens(
    auth_client: AsyncClient,
    db_session: AsyncSession
) -> None:
    from app.core.tokens import decode_access_token
    from app.core.refresh_tokens import hash_refresh_token
    from app.repositories.refresh_token import get_by_hash

    user = await register_user(
        db_session,
        UserCreate(
            email="refresh-api@example.com",
            password="StrongPass123!"
        )
    )

    login_response = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "refresh-api@example.com",
            "password": "StrongPass123!"
        }
    )

    old_token = login_response.cookies.get("refresh_token")
    csrf_token = login_response.cookies.get("csrf_token")
    assert old_token is not None
    assert csrf_token is not None

    response = await auth_client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": csrf_token}
    )

    assert response.status_code == 200

    new_token = response.cookies.get("refresh_token")
    assert new_token is not None
    assert new_token != old_token

    access_token = response.json()["access_token"]
    payload = decode_access_token(access_token)

    assert payload["sub"] == str(user.id)

    old_record = await get_by_hash(
        db_session,
        hash_refresh_token(old_token)
    )

    new_record = await get_by_hash(
        db_session,
        hash_refresh_token(new_token)
    )

    assert old_record is not None
    assert old_record.revoked_at is not None

    assert new_record is not None
    assert new_record.revoked_at is None
    assert new_record.family_id == old_record.family_id


async def test_refresh_returns_401_without_cookie(
    auth_client: AsyncClient
) -> None:
    response = await auth_client.post(
        "/api/v1/auth/refresh"
    )

    assert response.status_code == 401


async def test_refresh_reuse_revokes_token_family(
    auth_client: AsyncClient,
    db_session: AsyncSession
) -> None:
    from sqlalchemy import select

    from app.core.refresh_tokens import hash_refresh_token
    from app.models.refresh_token import RefreshToken
    from app.repositories.refresh_token import get_by_hash

    await register_user(
        db_session,
        UserCreate(
            email="reuse-api@example.com",
            password="StrongPass123!"
        )
    )

    login_response = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "reuse-api@example.com",
            "password": "StrongPass123!"
        }
    )

    old_token = login_response.cookies.get("refresh_token")
    old_csrf = login_response.cookies.get("csrf_token")
    assert old_token is not None
    assert old_csrf is not None

    old_record = await get_by_hash(
        db_session,
        hash_refresh_token(old_token)
    )

    assert old_record is not None
    family_id = old_record.family_id

    first_refresh = await auth_client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": old_csrf}
    )

    assert first_refresh.status_code == 200

    # Повторно отправляем именно старый токен
    auth_client.cookies.clear()
    auth_client.cookies.set(
        "refresh_token",
        old_token,
        path="/api/v1/auth"
    )
    auth_client.cookies.set(
        "csrf_token",
        old_csrf,
        path="/api/v1/auth"
    )

    reuse_response = await auth_client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": old_csrf}
    )

    assert reuse_response.status_code == 401

    statement = select(RefreshToken).where(
        RefreshToken.family_id == family_id
    )

    result = await db_session.execute(statement)
    family_tokens = result.scalars().all()

    assert len(family_tokens) == 2

    assert all(
        token.revoked_at is not None
        for token in family_tokens
    )


async def test_refresh_rejects_invalid_csrf(
    auth_client: AsyncClient,
    db_session: AsyncSession
) -> None:
    await register_user(
        db_session,
        UserCreate(
            email="csrf-test@example.com",
            password="StrongPass123!"
        )
    )

    login_response = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "csrf-test@example.com",
            "password": "StrongPass123!"
        }
    )

    assert login_response.status_code == 200
    assert login_response.cookies.get("csrf_token") is not None

    missing_header = await auth_client.post(
        "/api/v1/auth/refresh"
    )

    assert missing_header.status_code == 403

    invalid_header = await auth_client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": "invalid-csrf-token"}
    )

    assert invalid_header.status_code == 403
