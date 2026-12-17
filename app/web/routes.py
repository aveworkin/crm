import hmac
import secrets
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.models.client import Client
from app.models.deal import Deal
from app.models.notification import Notification
from app.models.task import Task
from app.models.user import User
from app.schemas.client import ClientCreate, ClientUpdate
from app.schemas.deal import DealCreate, DealUpdate
from app.schemas.task import TaskCreate, TaskUpdate
from app.services.auth import authenticate_user
from app.services.client import (
    create_client as create_client_service,
    delete_client as delete_client_service,
    list_clients,
    update_client as update_client_service,
)
from app.services.deal import (
    create_deal as create_deal_service,
    delete_deal as delete_deal_service,
    list_deals,
    update_deal as update_deal_service,
)
from app.services.exceptions import InvalidCredentials
from app.services.notification import (
    delete_notification as delete_notification_service,
    get_unread_count,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)
from app.services.task import (
    create_task as create_task_service,
    delete_task as delete_task_service,
    list_tasks,
    update_task as update_task_service,
)
from app.web.dependencies import get_web_current_user


router = APIRouter(tags=["web"])
templates = Jinja2Templates(directory="app/templates")


def get_csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")

    if not isinstance(token, str):
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token

    return token


def validate_web_csrf(request: Request, submitted_token: str) -> None:
    expected_token = request.session.get("csrf_token")

    if (
        not isinstance(expected_token, str)
        or not hmac.compare_digest(expected_token, submitted_token)
    ):
        raise HTTPException(status_code=403, detail="CSRF validation failed")


def render_page(request: Request, name: str, **context):
    return templates.TemplateResponse(
        request=request,
        name=name,
        context={
            "request": request,
            "csrf_token": get_csrf_token(request),
            **context,
        },
    )


def parse_local_datetime(value: str) -> datetime | None:
    if not value.strip():
        return None

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date/time") from None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo("Europe/Amsterdam"))

    return parsed


def optional_text(value: str) -> str | None:
    value = value.strip()
    return value or None


def optional_int(value: str) -> int | None:
    value = value.strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid ID") from None


def validate_schema(schema):
    try:
        return schema
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# Authentication

@router.get("/")
async def home():
    return RedirectResponse("/dashboard", status_code=303)


@router.get("/login")
async def login_page(request: Request):
    if request.session.get("user_id"):
        return RedirectResponse("/dashboard", status_code=303)

    return render_page(request, "login.html", error=None)


@router.post("/login")
async def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
):
    validate_web_csrf(request, csrf_token)

    try:
        user = await authenticate_user(session, email=email, password=password)
    except InvalidCredentials:
        return render_page(
            request,
            "login.html",
            error="Invalid email or password",
        )

    request.session.clear()
    request.session["user_id"] = user.id
    request.session["csrf_token"] = secrets.token_urlsafe(32)

    return RedirectResponse("/dashboard", status_code=303)


@router.post("/logout")
async def logout(
    request: Request,
    csrf_token: str = Form(...),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# Dashboard

@router.get("/dashboard")
async def dashboard(
    request: Request,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    clients_count = await session.scalar(
        select(func.count(Client.id)).where(Client.owner_id == current_user.id)
    )
    deals_count = await session.scalar(
        select(func.count(Deal.id)).where(Deal.owner_id == current_user.id)
    )
    active_deals_count = await session.scalar(
        select(func.count(Deal.id)).where(
            Deal.owner_id == current_user.id,
            Deal.status.in_(["new", "in_progress"]),
        )
    )
    active_tasks_count = await session.scalar(
        select(func.count(Task.id)).where(
            Task.owner_id == current_user.id,
            Task.status.in_(["todo", "in_progress"]),
        )
    )
    unread_count = await get_unread_count(session, current_user.id)
    recent_tasks = await list_tasks(
        session,
        current_user.id,
        limit=5,
        offset=0,
    )

    return render_page(
        request,
        "dashboard.html",
        user=current_user,
        clients_count=clients_count or 0,
        deals_count=deals_count or 0,
        active_deals_count=active_deals_count or 0,
        active_tasks_count=active_tasks_count or 0,
        unread_count=unread_count,
        recent_tasks=recent_tasks,
    )


# Clients

@router.get("/clients")
async def clients_page(
    request: Request,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    clients = await list_clients(session, current_user.id)
    return render_page(
        request, "clients.html", user=current_user, clients=clients
    )


@router.post("/clients")
async def create_client_web(
    request: Request,
    name: str = Form(...),
    email: str = Form(""),
    phone: str = Form(""),
    company: str = Form(""),
    notes: str = Form(""),
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)

    try:
        data = ClientCreate(
            name=name,
            email=optional_text(email),
            phone=optional_text(phone),
            company=optional_text(company),
            notes=optional_text(notes),
        )
        await create_client_service(session, current_user.id, data)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return RedirectResponse("/clients", status_code=303)


@router.post("/clients/{client_id}/update")
async def update_client_web(
    client_id: int,
    request: Request,
    name: str = Form(...),
    email: str = Form(""),
    phone: str = Form(""),
    company: str = Form(""),
    notes: str = Form(""),
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)

    try:
        data = ClientUpdate(
            name=name,
            email=optional_text(email),
            phone=optional_text(phone),
            company=optional_text(company),
            notes=optional_text(notes),
        )
        await update_client_service(
            session, client_id, current_user.id, data
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return RedirectResponse("/clients", status_code=303)


@router.post("/clients/{client_id}/delete")
async def remove_client_web(
    client_id: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)
    await delete_client_service(session, client_id, current_user.id)
    return RedirectResponse("/clients", status_code=303)


# Deals

@router.get("/deals")
async def deals_page(
    request: Request,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    deals = await list_deals(session, current_user.id)
    clients = await list_clients(session, current_user.id)
    return render_page(
        request,
        "deals.html",
        user=current_user,
        deals=deals,
        clients=clients,
    )


@router.post("/deals")
async def create_deal_web(
    request: Request,
    client_id: str = Form(...),
    title: str = Form(...),
    amount: str = Form(...),
    description: str = Form(""),
    currency: str = Form("EUR"),
    status: str = Form("new"),
    expected_close_date: str = Form(""),
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)

    try:
        data = DealCreate(
            client_id=int(client_id),
            title=title,
            amount=Decimal(amount),
            description=optional_text(description),
            currency=currency,
            status=status,
            expected_close_date=optional_text(expected_close_date),
        )
        await create_deal_service(session, current_user.id, data)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return RedirectResponse("/deals", status_code=303)


@router.post("/deals/{deal_id}/status")
async def update_deal_status_web(
    deal_id: int,
    request: Request,
    status: str = Form(...),
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)

    if status not in {"new", "in_progress", "won", "lost"}:
        raise HTTPException(status_code=422, detail="Invalid deal status")

    await update_deal_service(
        session,
        deal_id,
        current_user.id,
        DealUpdate(status=status),
    )
    return RedirectResponse("/deals", status_code=303)


@router.post("/deals/{deal_id}/delete")
async def remove_deal_web(
    deal_id: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)
    await delete_deal_service(session, deal_id, current_user.id)
    return RedirectResponse("/deals", status_code=303)


# Tasks

@router.get("/tasks")
async def tasks_page(
    request: Request,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    tasks = await list_tasks(session, current_user.id)
    clients = await list_clients(session, current_user.id)
    deals = await list_deals(session, current_user.id)
    return render_page(
        request,
        "tasks.html",
        user=current_user,
        tasks=tasks,
        clients=clients,
        deals=deals,
    )


@router.post("/tasks")
async def create_task_web(
    request: Request,
    title: str = Form(...),
    description: str = Form(""),
    client_id: str = Form(""),
    deal_id: str = Form(""),
    status: str = Form("todo"),
    priority: str = Form("medium"),
    due_at: str = Form(""),
    reminder_at: str = Form(""),
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)

    try:
        data = TaskCreate(
            title=title,
            description=optional_text(description),
            client_id=optional_int(client_id),
            deal_id=optional_int(deal_id),
            status=status,
            priority=priority,
            due_at=parse_local_datetime(due_at),
            reminder_at=parse_local_datetime(reminder_at),
        )
        await create_task_service(session, current_user.id, data)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return RedirectResponse("/tasks", status_code=303)


@router.post("/tasks/{task_id}/status")
async def update_task_status_web(
    task_id: int,
    request: Request,
    status: str = Form(...),
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)

    if status not in {"todo", "in_progress", "completed", "cancelled"}:
        raise HTTPException(status_code=422, detail="Invalid task status")

    await update_task_service(
        session,
        task_id,
        current_user.id,
        TaskUpdate(status=status),
    )
    return RedirectResponse("/tasks", status_code=303)


@router.post("/tasks/{task_id}/delete")
async def remove_task_web(
    task_id: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)
    await delete_task_service(session, task_id, current_user.id)
    return RedirectResponse("/tasks", status_code=303)


# Notifications

@router.get("/notifications")
async def notifications_page(
    request: Request,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    notifications = await list_notifications(
        session, current_user.id, limit=100
    )
    unread_count = await get_unread_count(session, current_user.id)

    return render_page(
        request,
        "notifications.html",
        user=current_user,
        notifications=notifications,
        unread_count=unread_count,
    )


@router.post("/notifications/read-all")
async def read_all_notifications_web(
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)
    await mark_all_notifications_read(session, current_user.id)
    return RedirectResponse("/notifications", status_code=303)


@router.post("/notifications/{notification_id}/read")
async def read_notification_web(
    notification_id: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)
    await mark_notification_read(
        session, notification_id, current_user.id
    )
    return RedirectResponse("/notifications", status_code=303)


@router.post("/notifications/{notification_id}/delete")
async def remove_notification_web(
    notification_id: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_web_current_user),
):
    validate_web_csrf(request, csrf_token)
    await delete_notification_service(
        session, notification_id, current_user.id
    )
    return RedirectResponse("/notifications", status_code=303)
