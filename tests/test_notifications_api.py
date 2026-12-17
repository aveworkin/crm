from collections.abc import AsyncIterator
from datetime import datetime, timezone

import pytest_asyncio

from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.main import app
from app.models.notification import Notification
from app.models.task import Task
from app.models.user import User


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

    return {
        "Authorization": f"Bearer {login.json()['access_token']}",
    }


async def get_user_id(
    session: AsyncSession,
    email: str,
) -> int:

    result = await session.execute(
        select(User.id).where(User.email == email)
    )

    return result.scalar_one()


async def create_notification(
    session: AsyncSession,
    user_id: int,
    title: str,
) -> int:

    task = Task(
        owner_id=user_id,
        title=f"Task for {title}",
        status="todo",
        priority="medium",
    )

    session.add(task)
    await session.flush()

    notification = Notification(
        user_id=user_id,
        task_id=task.id,
        title=title,
        message=f"Test message: {title}",
        reminder_at=datetime.now(timezone.utc),
    )

    session.add(notification)
    await session.commit()
    await session.refresh(notification)

    return notification.id


async def test_notifications_require_authentication(
    api_client: AsyncClient,
) -> None:

    response = await api_client.get("/api/v1/notifications/")
    assert response.status_code == 401

    response = await api_client.get(
        "/api/v1/notifications/unread-count"
    )
    assert response.status_code == 401

    response = await api_client.patch(
        "/api/v1/notifications/read-all"
    )
    assert response.status_code == 401


async def test_notification_api_endpoints(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:

    email = "notifications-api@example.com"

    headers = await register_and_login(
        api_client,
        email,
    )

    user_id = await get_user_id(db_session, email)

    first_id = await create_notification(
        db_session,
        user_id,
        "First notification",
    )

    second_id = await create_notification(
        db_session,
        user_id,
        "Second notification",
    )

    # READ LIST
    response = await api_client.get(
        "/api/v1/notifications/",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

    notification_ids = {
        item["id"] for item in response.json()
    }

    assert notification_ids == {first_id, second_id}

    # FILTER UNREAD
    response = await api_client.get(
        "/api/v1/notifications/?unread_only=true",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

    # UNREAD COUNT
    response = await api_client.get(
        "/api/v1/notifications/unread-count",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {"unread_count": 2}

    # MARK ONE AS READ
    response = await api_client.patch(
        f"/api/v1/notifications/{first_id}/read",
        headers=headers,
    )

    assert response.status_code == 200

    first_read_at = response.json()["read_at"]
    assert first_read_at is not None

    # MARK THE SAME NOTIFICATION AS READ AGAIN
    response = await api_client.patch(
        f"/api/v1/notifications/{first_id}/read",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["read_at"] == first_read_at

    # UNREAD COUNT AFTER READING ONE
    response = await api_client.get(
        "/api/v1/notifications/unread-count",
        headers=headers,
    )

    assert response.json() == {"unread_count": 1}

    # MARK ALL AS READ
    response = await api_client.patch(
        "/api/v1/notifications/read-all",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {"updated_count": 1}

    # REPEATED MARK-ALL IS IDEMPOTENT
    response = await api_client.patch(
        "/api/v1/notifications/read-all",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {"updated_count": 0}

    # UNREAD COUNT MUST BE ZERO
    response = await api_client.get(
        "/api/v1/notifications/unread-count",
        headers=headers,
    )

    assert response.json() == {"unread_count": 0}

    # DELETE NOTIFICATION
    response = await api_client.delete(
        f"/api/v1/notifications/{first_id}",
        headers=headers,
    )

    assert response.status_code == 204

    # VERIFY DELETION
    response = await api_client.get(
        "/api/v1/notifications/",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == second_id

    # MISSING NOTIFICATION
    response = await api_client.patch(
        "/api/v1/notifications/999999/read",
        headers=headers,
    )

    assert response.status_code == 404

    response = await api_client.delete(
        "/api/v1/notifications/999999",
        headers=headers,
    )

    assert response.status_code == 404


async def test_notifications_are_isolated_between_users(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:

    first_email = "first-notification-owner@example.com"
    second_email = "second-notification-owner@example.com"

    first_headers = await register_and_login(
        api_client,
        first_email,
    )

    second_headers = await register_and_login(
        api_client,
        second_email,
    )

    first_user_id = await get_user_id(
        db_session,
        first_email,
    )

    notification_id = await create_notification(
        db_session,
        first_user_id,
        "Private notification",
    )

    # ANOTHER USER CANNOT SEE THE NOTIFICATION
    response = await api_client.get(
        "/api/v1/notifications/",
        headers=second_headers,
    )

    assert response.status_code == 200
    assert response.json() == []

    # ANOTHER USER HAS NO UNREAD NOTIFICATIONS
    response = await api_client.get(
        "/api/v1/notifications/unread-count",
        headers=second_headers,
    )

    assert response.json() == {"unread_count": 0}

    # ANOTHER USER CANNOT MARK IT AS READ
    response = await api_client.patch(
        f"/api/v1/notifications/{notification_id}/read",
        headers=second_headers,
    )

    assert response.status_code == 404

    # ANOTHER USER CANNOT DELETE IT
    response = await api_client.delete(
        f"/api/v1/notifications/{notification_id}",
        headers=second_headers,
    )

    assert response.status_code == 404

    # ORIGINAL OWNER STILL HAS ACCESS
    response = await api_client.get(
        "/api/v1/notifications/",
        headers=first_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == notification_id
