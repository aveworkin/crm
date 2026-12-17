from collections.abc import AsyncIterator

import pytest_asyncio

from httpx2 import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.main import app


@pytest_asyncio.fixture
async def api_client(
    db_session: AsyncSession,
) -> AsyncIterator[AsyncClient]:

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session] = override_get_session

    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.pop(get_session, None)


async def register_and_login(
    client: AsyncClient,
    email: str,
) -> dict[str, str]:

    registration = await client.post(
        "/api/v1/users/",
        json={
            "email": email,
            "password": "StrongPass123!",
        },
    )

    assert registration.status_code == 201

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": "StrongPass123!",
        },
    )

    assert login.status_code == 200

    access_token = login.json()["access_token"]

    return {
        "Authorization": f"Bearer {access_token}",
    }


async def test_clients_require_authentication(
    api_client: AsyncClient,
) -> None:

    response = await api_client.get("/api/v1/clients/")

    assert response.status_code == 401

    response = await api_client.post(
        "/api/v1/clients/",
        json={"name": "Unauthorized Client"},
    )

    assert response.status_code == 401


async def test_client_crud_endpoints(
    api_client: AsyncClient,
) -> None:

    headers = await register_and_login(
        api_client,
        "clients-crud@example.com",
    )

    # CREATE
    create_response = await api_client.post(
        "/api/v1/clients/",
        headers=headers,
        json={
            "name": "John Smith",
            "email": "john@example.com",
            "phone": "+31612345678",
            "company": "Example Ltd",
            "notes": "First contact",
            "owner_id": 999999,
        },
    )

    assert create_response.status_code == 201

    created = create_response.json()

    client_id = created["id"]

    assert created["name"] == "John Smith"
    assert created["email"] == "john@example.com"
    assert created["phone"] == "+31612345678"
    assert "owner_id" not in created

    # READ ONE
    read_response = await api_client.get(
        f"/api/v1/clients/{client_id}",
        headers=headers,
    )

    assert read_response.status_code == 200
    assert read_response.json()["id"] == client_id

    # READ LIST
    list_response = await api_client.get(
        "/api/v1/clients/",
        headers=headers,
    )

    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    # UPDATE
    update_response = await api_client.patch(
        f"/api/v1/clients/{client_id}",
        headers=headers,
        json={
            "name": "John Updated",
            "phone": None,
        },
    )

    assert update_response.status_code == 200

    updated = update_response.json()

    assert updated["name"] == "John Updated"
    assert updated["phone"] is None
    assert updated["email"] == "john@example.com"

    # DELETE
    delete_response = await api_client.delete(
        f"/api/v1/clients/{client_id}",
        headers=headers,
    )

    assert delete_response.status_code == 204

    # VERIFY DELETION
    missing_response = await api_client.get(
        f"/api/v1/clients/{client_id}",
        headers=headers,
    )

    assert missing_response.status_code == 404


async def test_clients_are_isolated_between_users(
    api_client: AsyncClient,
) -> None:

    first_user_headers = await register_and_login(
        api_client,
        "first-client-owner@example.com",
    )

    second_user_headers = await register_and_login(
        api_client,
        "second-client-owner@example.com",
    )

    create_response = await api_client.post(
        "/api/v1/clients/",
        headers=first_user_headers,
        json={
            "name": "Private Client",
        },
    )

    assert create_response.status_code == 201

    client_id = create_response.json()["id"]

    # Another user cannot see the client's details.
    response = await api_client.get(
        f"/api/v1/clients/{client_id}",
        headers=second_user_headers,
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Client not found"}

    # Another user cannot see the client in the list.
    response = await api_client.get(
        "/api/v1/clients/",
        headers=second_user_headers,
    )

    assert response.status_code == 200
    assert response.json() == []

    # Another user cannot modify the client's data.
    response = await api_client.patch(
        f"/api/v1/clients/{client_id}",
        headers=second_user_headers,
        json={"name": "Hijacked"},
    )

    assert response.status_code == 404

    # Another user cannot delete the client.
    response = await api_client.delete(
        f"/api/v1/clients/{client_id}",
        headers=second_user_headers,
    )

    assert response.status_code == 404

    # The original owner still has access.
    response = await api_client.get(
        f"/api/v1/clients/{client_id}",
        headers=first_user_headers,
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Private Client"


async def test_client_api_validation_and_pagination(
    api_client: AsyncClient,
) -> None:

    headers = await register_and_login(
        api_client,
        "clients-validation@example.com",
    )

    # Invalid client data.
    response = await api_client.post(
        "/api/v1/clients/",
        headers=headers,
        json={"name": "   "},
    )

    assert response.status_code == 422

    # Create three clients.
    for name in ("Client A", "Client B", "Client C"):
        response = await api_client.post(
            "/api/v1/clients/",
            headers=headers,
            json={"name": name},
        )

        assert response.status_code == 201

    # Pagination.
    response = await api_client.get(
        "/api/v1/clients/?limit=1&offset=1",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    # Invalid pagination parameters.
    response = await api_client.get(
        "/api/v1/clients/?limit=0",
        headers=headers,
    )

    assert response.status_code == 422

    response = await api_client.get(
        "/api/v1/clients/?limit=101",
        headers=headers,
    )

    assert response.status_code == 422
