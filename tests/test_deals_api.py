from collections.abc import AsyncIterator
from decimal import Decimal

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


async def create_api_client_record(
    client: AsyncClient,
    headers: dict[str, str],
    name: str,
) -> int:

    response = await client.post(
        "/api/v1/clients/",
        headers=headers,
        json={"name": name},
    )

    assert response.status_code == 201

    return response.json()["id"]


async def test_deals_require_authentication(
    api_client: AsyncClient,
) -> None:

    response = await api_client.get("/api/v1/deals/")

    assert response.status_code == 401

    response = await api_client.post(
        "/api/v1/deals/",
        json={
            "client_id": 1,
            "title": "Unauthorized Deal",
            "amount": "100.00",
        },
    )

    assert response.status_code == 401


async def test_deal_crud_endpoints(
    api_client: AsyncClient,
) -> None:

    headers = await register_and_login(
        api_client,
        "deals-crud@example.com",
    )

    client_id = await create_api_client_record(
        api_client,
        headers,
        "John Smith",
    )

    # CREATE
    create_response = await api_client.post(
        "/api/v1/deals/",
        headers=headers,
        json={
            "client_id": client_id,
            "title": "Website Development",
            "description": "Development of a business website",
            "amount": "1250.50",
            "currency": "EUR",
            "status": "new",
            "expected_close_date": "2027-02-15",
            "owner_id": 999999,
        },
    )

    assert create_response.status_code == 201

    created = create_response.json()

    deal_id = created["id"]

    assert created["client_id"] == client_id
    assert created["title"] == "Website Development"
    assert Decimal(created["amount"]) == Decimal("1250.50")
    assert created["currency"] == "EUR"
    assert created["status"] == "new"
    assert "owner_id" not in created

    # READ ONE
    read_response = await api_client.get(
        f"/api/v1/deals/{deal_id}",
        headers=headers,
    )

    assert read_response.status_code == 200
    assert read_response.json()["id"] == deal_id

    # READ LIST
    list_response = await api_client.get(
        "/api/v1/deals/",
        headers=headers,
    )

    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    # UPDATE
    update_response = await api_client.patch(
        f"/api/v1/deals/{deal_id}",
        headers=headers,
        json={
            "title": "Website Development Updated",
            "amount": "1500.75",
            "status": "won",
            "expected_close_date": None,
        },
    )

    assert update_response.status_code == 200

    updated = update_response.json()

    assert updated["title"] == "Website Development Updated"
    assert Decimal(updated["amount"]) == Decimal("1500.75")
    assert updated["status"] == "won"
    assert updated["expected_close_date"] is None

    # DELETE
    delete_response = await api_client.delete(
        f"/api/v1/deals/{deal_id}",
        headers=headers,
    )

    assert delete_response.status_code == 204

    # VERIFY DELETION
    missing_response = await api_client.get(
        f"/api/v1/deals/{deal_id}",
        headers=headers,
    )

    assert missing_response.status_code == 404


async def test_deals_filtering_and_pagination(
    api_client: AsyncClient,
) -> None:

    headers = await register_and_login(
        api_client,
        "deals-filter@example.com",
    )

    first_client_id = await create_api_client_record(
        api_client,
        headers,
        "Client One",
    )

    second_client_id = await create_api_client_record(
        api_client,
        headers,
        "Client Two",
    )

    deal_data = [
        {
            "client_id": first_client_id,
            "title": "Deal One",
            "amount": "100.00",
            "status": "new",
        },
        {
            "client_id": first_client_id,
            "title": "Deal Two",
            "amount": "200.00",
            "status": "won",
        },
        {
            "client_id": second_client_id,
            "title": "Deal Three",
            "amount": "300.00",
            "status": "in_progress",
        },
    ]

    created_ids = []

    for data in deal_data:
        response = await api_client.post(
            "/api/v1/deals/",
            headers=headers,
            json=data,
        )

        assert response.status_code == 201
        created_ids.append(response.json()["id"])

    # Filter by status.
    response = await api_client.get(
        "/api/v1/deals/?status=new",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == created_ids[0]

    # Filter by client.
    response = await api_client.get(
        f"/api/v1/deals/?client_id={first_client_id}",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

    # Filter by client and status together.
    response = await api_client.get(
        f"/api/v1/deals/?client_id={first_client_id}&status=won",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == created_ids[1]

    # Pagination.
    response = await api_client.get(
        "/api/v1/deals/?limit=1&offset=1",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


async def test_deals_are_isolated_between_users(
    api_client: AsyncClient,
) -> None:

    first_user_headers = await register_and_login(
        api_client,
        "first-deal-owner@example.com",
    )

    second_user_headers = await register_and_login(
        api_client,
        "second-deal-owner@example.com",
    )

    first_client_id = await create_api_client_record(
        api_client,
        first_user_headers,
        "Private Client",
    )

    # The second user cannot create a deal for the first user's client.
    response = await api_client.post(
        "/api/v1/deals/",
        headers=second_user_headers,
        json={
            "client_id": first_client_id,
            "title": "Foreign Client Deal",
            "amount": "100.00",
        },
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Client not found"}

    # The first user creates their own deal.
    create_response = await api_client.post(
        "/api/v1/deals/",
        headers=first_user_headers,
        json={
            "client_id": first_client_id,
            "title": "Private Deal",
            "amount": "500.00",
        },
    )

    assert create_response.status_code == 201

    deal_id = create_response.json()["id"]

    # The second user cannot read the deal.
    response = await api_client.get(
        f"/api/v1/deals/{deal_id}",
        headers=second_user_headers,
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Deal not found"}

    # The second user cannot see it in the list.
    response = await api_client.get(
        "/api/v1/deals/",
        headers=second_user_headers,
    )

    assert response.status_code == 200
    assert response.json() == []

    # The second user cannot modify it.
    response = await api_client.patch(
        f"/api/v1/deals/{deal_id}",
        headers=second_user_headers,
        json={"title": "Hijacked Deal"},
    )

    assert response.status_code == 404

    # The second user cannot delete it.
    response = await api_client.delete(
        f"/api/v1/deals/{deal_id}",
        headers=second_user_headers,
    )

    assert response.status_code == 404

    # The original owner retains access.
    response = await api_client.get(
        f"/api/v1/deals/{deal_id}",
        headers=first_user_headers,
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Private Deal"


async def test_deal_api_validation(
    api_client: AsyncClient,
) -> None:

    headers = await register_and_login(
        api_client,
        "deals-validation@example.com",
    )

    client_id = await create_api_client_record(
        api_client,
        headers,
        "Validation Client",
    )

    invalid_payloads = [
        {
            "client_id": client_id,
            "title": "Negative Amount",
            "amount": "-100.00",
        },
        {
            "client_id": client_id,
            "title": "Invalid Precision",
            "amount": "100.123",
        },
        {
            "client_id": client_id,
            "title": "Invalid Currency",
            "amount": "100.00",
            "currency": "eu",
        },
        {
            "client_id": client_id,
            "title": "Invalid Status",
            "amount": "100.00",
            "status": "pending",
        },
        {
            "client_id": client_id,
            "title": "   ",
            "amount": "100.00",
        },
    ]

    for payload in invalid_payloads:
        response = await api_client.post(
            "/api/v1/deals/",
            headers=headers,
            json=payload,
        )

        assert response.status_code == 422

    # Invalid filter values.
    response = await api_client.get(
        "/api/v1/deals/?status=pending",
        headers=headers,
    )

    assert response.status_code == 422

    response = await api_client.get(
        "/api/v1/deals/?limit=101",
        headers=headers,
    )

    assert response.status_code == 422

    response = await api_client.get(
        "/api/v1/deals/?client_id=0",
        headers=headers,
    )

    assert response.status_code == 422
