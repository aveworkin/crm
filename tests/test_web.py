from collections.abc import AsyncIterator
from datetime import datetime, timezone
from html.parser import HTMLParser

import pytest_asyncio

from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.main import app
from app.models.client import Client
from app.models.deal import Deal
from app.models.notification import Notification
from app.models.task import Task
from app.models.user import User


class CSRFParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.token = None

    def handle_starttag(self, tag, attrs):
        if tag != "input":
            return

        values = dict(attrs)

        if values.get("name") == "csrf_token":
            self.token = values.get("value")


def extract_csrf(html: str) -> str:
    parser = CSRFParser()
    parser.feed(html)
    assert parser.token is not None
    return parser.token


@pytest_asyncio.fixture
async def web_client(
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
        ) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)


async def register_user(client: AsyncClient, email: str) -> None:
    response = await client.post(
        "/api/v1/users/",
        json={
            "email": email,
            "password": "StrongPass123!",
        },
    )
    assert response.status_code == 201


async def login_web(client: AsyncClient, email: str) -> str:
    await register_user(client, email)

    response = await client.get("/login")
    assert response.status_code == 200

    token = extract_csrf(response.text)

    response = await client.post(
        "/login",
        data={
            "email": email,
            "password": "StrongPass123!",
            "csrf_token": token,
        },
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/dashboard"

    response = await client.get("/dashboard")
    assert response.status_code == 200

    return extract_csrf(response.text)


async def get_user_id(session: AsyncSession, email: str) -> int:
    result = await session.execute(
        select(User.id).where(User.email == email)
    )
    return result.scalar_one()


async def get_client_id(session: AsyncSession, name: str) -> int:
    result = await session.execute(
        select(Client.id).where(Client.name == name)
    )
    return result.scalar_one()


async def get_deal_id(session: AsyncSession, title: str) -> int:
    result = await session.execute(
        select(Deal.id).where(Deal.title == title)
    )
    return result.scalar_one()


async def get_task_id(session: AsyncSession, title: str) -> int:
    result = await session.execute(
        select(Task.id).where(Task.title == title)
    )
    return result.scalar_one()


async def create_test_notification(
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


async def test_web_authentication_and_dashboard(
    web_client: AsyncClient,
) -> None:
    response = await web_client.get("/dashboard")
    assert response.status_code == 303
    assert response.headers["location"] == "/login"

    response = await web_client.get("/")
    assert response.status_code == 303
    assert response.headers["location"] == "/dashboard"

    email = "web-dashboard@example.com"
    await register_user(web_client, email)

    response = await web_client.get("/login")
    assert response.status_code == 200
    assert "Welcome back" in response.text

    token = extract_csrf(response.text)

    response = await web_client.post(
        "/login",
        data={
            "email": email,
            "password": "StrongPass123!",
            "csrf_token": "invalid-token",
        },
    )
    assert response.status_code == 403

    response = await web_client.post(
        "/login",
        data={
            "email": email,
            "password": "WrongPassword123!",
            "csrf_token": token,
        },
    )
    assert response.status_code == 200
    assert "Invalid email or password" in response.text

    response = await web_client.post(
        "/login",
        data={
            "email": email,
            "password": "StrongPass123!",
            "csrf_token": token,
        },
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/dashboard"

    response = await web_client.get("/dashboard")
    assert response.status_code == 200
    assert "Dashboard" in response.text
    assert "Total clients" in response.text
    assert "Total deals" in response.text
    assert "Active tasks" in response.text
    assert email in response.text

    response = await web_client.get("/login")
    assert response.status_code == 303

    token = extract_csrf(
        (await web_client.get("/dashboard")).text
    )

    response = await web_client.post(
        "/logout",
        data={"csrf_token": token},
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/login"

    response = await web_client.get("/dashboard")
    assert response.status_code == 303


async def test_web_clients_crud(
    web_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    email = "web-clients@example.com"
    token = await login_web(web_client, email)

    response = await web_client.get("/clients")
    assert response.status_code == 200
    assert "All clients" in response.text

    response = await web_client.post(
        "/clients",
        data={
            "csrf_token": token,
            "name": "Web Client",
            "email": "webclient@example.com",
            "phone": "+31612345678",
            "company": "Example Ltd",
            "notes": "Created through web interface",
        },
    )
    assert response.status_code == 303

    client_id = await get_client_id(db_session, "Web Client")

    response = await web_client.get("/clients")
    assert response.status_code == 200
    assert "Web Client" in response.text
    assert "webclient@example.com" in response.text
    assert "Example Ltd" in response.text

    response = await web_client.post(
        f"/clients/{client_id}/update",
        data={
            "csrf_token": token,
            "name": "Updated Web Client",
            "email": "",
            "phone": "",
            "company": "Updated Ltd",
            "notes": "Updated notes",
        },
    )
    assert response.status_code == 303

    response = await web_client.get("/clients")
    assert "Updated Web Client" in response.text
    assert "Updated Ltd" in response.text

    response = await web_client.post(
        f"/clients/{client_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 303

    response = await web_client.get("/clients")
    assert response.status_code == 200
    assert "No clients yet" in response.text

    response = await web_client.post(
        "/clients",
        data={
            "csrf_token": "invalid",
            "name": "Rejected Client",
        },
    )
    assert response.status_code == 403


async def test_web_deals_and_tasks(
    web_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    email = "web-deals-tasks@example.com"
    token = await login_web(web_client, email)

    response = await web_client.post(
        "/clients",
        data={
            "csrf_token": token,
            "name": "Deal Client",
        },
    )
    assert response.status_code == 303

    client_id = await get_client_id(db_session, "Deal Client")

    response = await web_client.get("/deals")
    assert response.status_code == 200
    assert "Create deal" in response.text

    response = await web_client.post(
        "/deals",
        data={
            "csrf_token": token,
            "client_id": str(client_id),
            "title": "Website Project",
            "amount": "1250.50",
            "description": "Development project",
            "currency": "EUR",
            "status": "new",
            "expected_close_date": "2030-06-30",
        },
    )
    assert response.status_code == 303

    deal_id = await get_deal_id(db_session, "Website Project")

    response = await web_client.get("/deals")
    assert response.status_code == 200
    assert "Website Project" in response.text
    assert "1250.50" in response.text

    response = await web_client.post(
        f"/deals/{deal_id}/status",
        data={
            "csrf_token": token,
            "status": "won",
        },
    )
    assert response.status_code == 303

    response = await web_client.post(
        f"/deals/{deal_id}/status",
        data={
            "csrf_token": token,
            "status": "invalid",
        },
    )
    assert response.status_code == 422

    response = await web_client.post(
        f"/deals/{deal_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 303

    response = await web_client.get("/tasks")
    assert response.status_code == 200
    assert "Create task" in response.text

    response = await web_client.post(
        "/tasks",
        data={
            "csrf_token": token,
            "title": "Prepare project report",
            "description": "Monthly report",
            "client_id": "",
            "deal_id": "",
            "status": "todo",
            "priority": "high",
            "due_at": "2030-06-01T12:00",
            "reminder_at": "2030-06-01T11:00",
        },
    )
    assert response.status_code == 303

    task_id = await get_task_id(
        db_session,
        "Prepare project report",
    )

    response = await web_client.get("/tasks")
    assert response.status_code == 200
    assert "Prepare project report" in response.text

    response = await web_client.post(
        f"/tasks/{task_id}/status",
        data={
            "csrf_token": token,
            "status": "completed",
        },
    )
    assert response.status_code == 303

    response = await web_client.post(
        f"/tasks/{task_id}/status",
        data={
            "csrf_token": token,
            "status": "invalid",
        },
    )
    assert response.status_code == 422

    response = await web_client.post(
        "/tasks",
        data={
            "csrf_token": token,
            "title": "Invalid date task",
            "due_at": "not-a-date",
        },
    )
    assert response.status_code == 422

    response = await web_client.post(
        f"/tasks/{task_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 303

    response = await web_client.get("/tasks")
    assert response.status_code == 200
    assert "No tasks yet" in response.text


async def test_web_notifications(
    web_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    email = "web-notifications@example.com"
    token = await login_web(web_client, email)

    user_id = await get_user_id(db_session, email)

    first_id = await create_test_notification(
        db_session,
        user_id,
        "First web notification",
    )
    second_id = await create_test_notification(
        db_session,
        user_id,
        "Second web notification",
    )

    response = await web_client.get("/notifications")
    assert response.status_code == 200
    assert "First web notification" in response.text
    assert "Second web notification" in response.text
    assert "2 unread" in response.text

    response = await web_client.post(
        f"/notifications/{first_id}/read",
        data={"csrf_token": token},
    )
    assert response.status_code == 303

    response = await web_client.get("/notifications")
    assert "1 unread" in response.text

    response = await web_client.post(
        "/notifications/read-all",
        data={"csrf_token": token},
    )
    assert response.status_code == 303

    response = await web_client.get("/notifications")
    assert "0 unread" in response.text

    response = await web_client.post(
        f"/notifications/{first_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 303

    response = await web_client.get("/notifications")
    assert "First web notification" not in response.text
    assert "Second web notification" in response.text

    response = await web_client.post(
        f"/notifications/{second_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 303

    response = await web_client.get("/notifications")
    assert "No notifications" in response.text
