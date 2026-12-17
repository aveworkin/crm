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


async def create_api_deal(
    client: AsyncClient,
    headers: dict[str, str],
    client_id: int,
    title: str,
) -> int:

    response = await client.post(
        "/api/v1/deals/",
        headers=headers,
        json={
            "client_id": client_id,
            "title": title,
            "amount": "500.00",
        },
    )

    assert response.status_code == 201

    return response.json()["id"]


async def test_tasks_require_authentication(
    api_client: AsyncClient,
) -> None:

    response = await api_client.get("/api/v1/tasks/")

    assert response.status_code == 401

    response = await api_client.post(
        "/api/v1/tasks/",
        json={"title": "Unauthorized Task"},
    )

    assert response.status_code == 401


async def test_task_crud_endpoints(
    api_client: AsyncClient,
) -> None:

    headers = await register_and_login(
        api_client,
        "tasks-crud@example.com",
    )

    client_id = await create_api_client_record(
        api_client,
        headers,
        "John Smith",
    )

    deal_id = await create_api_deal(
        api_client,
        headers,
        client_id,
        "Website Development",
    )

    # CREATE
    create_response = await api_client.post(
        "/api/v1/tasks/",
        headers=headers,
        json={
            "deal_id": deal_id,
            "title": "Call the client",
            "description": "Discuss project requirements",
            "priority": "high",
            "due_at": "2027-01-15T15:00:00+00:00",
            "reminder_at": "2027-01-15T14:00:00+00:00",
            "owner_id": 999999,
        },
    )

    assert create_response.status_code == 201

    created = create_response.json()

    task_id = created["id"]

    assert created["client_id"] == client_id
    assert created["deal_id"] == deal_id
    assert created["title"] == "Call the client"
    assert created["status"] == "todo"
    assert created["priority"] == "high"
    assert created["completed_at"] is None
    assert "owner_id" not in created

    # READ ONE
    read_response = await api_client.get(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
    )

    assert read_response.status_code == 200
    assert read_response.json()["id"] == task_id

    # READ LIST
    list_response = await api_client.get(
        "/api/v1/tasks/",
        headers=headers,
    )

    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    # COMPLETE TASK
    complete_response = await api_client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"status": "completed"},
    )

    assert complete_response.status_code == 200

    completed = complete_response.json()

    assert completed["status"] == "completed"
    assert completed["completed_at"] is not None

    # REOPEN TASK
    reopen_response = await api_client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"status": "in_progress"},
    )

    assert reopen_response.status_code == 200
    assert reopen_response.json()["completed_at"] is None

    # DELETE
    delete_response = await api_client.delete(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
    )

    assert delete_response.status_code == 204

    # VERIFY DELETION
    missing_response = await api_client.get(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
    )

    assert missing_response.status_code == 404


async def test_tasks_filtering_and_pagination(
    api_client: AsyncClient,
) -> None:

    headers = await register_and_login(
        api_client,
        "tasks-filter@example.com",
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

    first_deal_id = await create_api_deal(
        api_client,
        headers,
        first_client_id,
        "Deal One",
    )

    second_deal_id = await create_api_deal(
        api_client,
        headers,
        second_client_id,
        "Deal Two",
    )

    task_data = [
        {
            "deal_id": first_deal_id,
            "title": "Task One",
            "status": "todo",
            "priority": "high",
        },
        {
            "deal_id": first_deal_id,
            "title": "Task Two",
            "status": "in_progress",
            "priority": "low",
        },
        {
            "deal_id": second_deal_id,
            "title": "Task Three",
            "status": "completed",
            "priority": "urgent",
        },
    ]

    created_ids = []

    for data in task_data:
        response = await api_client.post(
            "/api/v1/tasks/",
            headers=headers,
            json=data,
        )

        assert response.status_code == 201
        created_ids.append(response.json()["id"])

    # FILTER BY STATUS
    response = await api_client.get(
        "/api/v1/tasks/?status=todo",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == created_ids[0]

    # FILTER BY PRIORITY
    response = await api_client.get(
        "/api/v1/tasks/?priority=urgent",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == created_ids[2]

    # FILTER BY CLIENT
    response = await api_client.get(
        f"/api/v1/tasks/?client_id={first_client_id}",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

    # FILTER BY DEAL
    response = await api_client.get(
        f"/api/v1/tasks/?deal_id={first_deal_id}",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

    # PAGINATION
    response = await api_client.get(
        "/api/v1/tasks/?limit=1&offset=1",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


async def test_tasks_are_isolated_between_users(
    api_client: AsyncClient,
) -> None:

    first_user_headers = await register_and_login(
        api_client,
        "first-task-owner@example.com",
    )

    second_user_headers = await register_and_login(
        api_client,
        "second-task-owner@example.com",
    )

    first_client_id = await create_api_client_record(
        api_client,
        first_user_headers,
        "Private Client",
    )

    first_deal_id = await create_api_deal(
        api_client,
        first_user_headers,
        first_client_id,
        "Private Deal",
    )

    # Another user cannot create a task for a foreign client.
    response = await api_client.post(
        "/api/v1/tasks/",
        headers=second_user_headers,
        json={
            "client_id": first_client_id,
            "title": "Foreign Client Task",
        },
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Client not found"}

    # Another user cannot create a task for a foreign deal.
    response = await api_client.post(
        "/api/v1/tasks/",
        headers=second_user_headers,
        json={
            "deal_id": first_deal_id,
            "title": "Foreign Deal Task",
        },
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Deal not found"}

    # Original owner creates a task.
    create_response = await api_client.post(
        "/api/v1/tasks/",
        headers=first_user_headers,
        json={
            "deal_id": first_deal_id,
            "title": "Private Task",
        },
    )

    assert create_response.status_code == 201

    task_id = create_response.json()["id"]

    # Foreign user cannot read it.
    response = await api_client.get(
        f"/api/v1/tasks/{task_id}",
        headers=second_user_headers,
    )

    assert response.status_code == 404

    # Foreign user cannot see it in the list.
    response = await api_client.get(
        "/api/v1/tasks/",
        headers=second_user_headers,
    )

    assert response.status_code == 200
    assert response.json() == []

    # Foreign user cannot modify it.
    response = await api_client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=second_user_headers,
        json={"title": "Hijacked Task"},
    )

    assert response.status_code == 404

    # Foreign user cannot delete it.
    response = await api_client.delete(
        f"/api/v1/tasks/{task_id}",
        headers=second_user_headers,
    )

    assert response.status_code == 404

    # Original owner retains access.
    response = await api_client.get(
        f"/api/v1/tasks/{task_id}",
        headers=first_user_headers,
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Private Task"


async def test_task_api_validation(
    api_client: AsyncClient,
) -> None:

    headers = await register_and_login(
        api_client,
        "tasks-validation@example.com",
    )

    client_id = await create_api_client_record(
        api_client,
        headers,
        "Validation Client",
    )

    invalid_payloads = [
        {"title": "   "},
        {"title": "Invalid Status", "status": "pending"},
        {"title": "Invalid Priority", "priority": "critical"},
        {
            "title": "Naive Datetime",
            "due_at": "2027-01-15T15:00:00",
        },
        {
            "title": "Invalid Reminder",
            "due_at": "2027-01-15T14:00:00+00:00",
            "reminder_at": "2027-01-15T15:00:00+00:00",
        },
    ]

    for payload in invalid_payloads:
        response = await api_client.post(
            "/api/v1/tasks/",
            headers=headers,
            json=payload,
        )

        assert response.status_code == 422

    # A task cannot combine a client with another client's deal.
    second_client_id = await create_api_client_record(
        api_client,
        headers,
        "Second Client",
    )

    deal_id = await create_api_deal(
        api_client,
        headers,
        client_id,
        "First Client Deal",
    )

    response = await api_client.post(
        "/api/v1/tasks/",
        headers=headers,
        json={
            "client_id": second_client_id,
            "deal_id": deal_id,
            "title": "Mismatched Links",
        },
    )

    assert response.status_code == 422

    # Invalid filters.
    response = await api_client.get(
        "/api/v1/tasks/?status=pending",
        headers=headers,
    )

    assert response.status_code == 422

    response = await api_client.get(
        "/api/v1/tasks/?priority=critical",
        headers=headers,
    )

    assert response.status_code == 422

    response = await api_client.get(
        "/api/v1/tasks/?limit=101",
        headers=headers,
    )

    assert response.status_code == 422
