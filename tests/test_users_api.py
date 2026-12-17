from collections.abc import AsyncIterator

import pytest_asyncio
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.main import app


@pytest_asyncio.fixture
async def client(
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
        ) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_session, None)


async def test_register_user_returns_201(
    client: AsyncClient
) -> None:
    response = await client.post(
        "/api/v1/users/",
        json={
            "email": "api-test@example.com",
            "password": "StrongPass123!"
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["email"] == "api-test@example.com"
    assert data["role"] == "user"
    assert "password" not in data
    assert "password_hash" not in data


async def test_register_user_returns_409(
    client: AsyncClient
) -> None:
    user_data = {
        "email": "duplicate-api@example.com",
        "password": "StrongPass123!"
    }

    first_response = await client.post(
        "/api/v1/users/",
        json=user_data
    )

    second_response = await client.post(
        "/api/v1/users/",
        json=user_data
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409

    assert second_response.json() == {
        "detail": "User with email duplicate-api@example.com already exists"
    }


async def test_register_user_returns_422(
    client: AsyncClient
) -> None:
    response = await client.post(
        "/api/v1/users/",
        json={
            "email": "wrong-email",
            "password": "123"
        }
    )

    assert response.status_code == 422

    errors = response.json()["detail"]

    assert any(
        error["loc"] == ["body", "email"]
        for error in errors
    )

    assert any(
        error["loc"] == ["body", "password"]
        for error in errors
    )
