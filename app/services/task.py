from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task
from app.repositories.client import get_client_by_id
from app.repositories.deal import get_deal_by_id
from app.repositories.task import (
    create_task as create_task_record,
    delete_task as delete_task_record,
    get_task_by_id,
    get_tasks as get_task_records,
    update_task as update_task_record,
)
from app.schemas.task import TaskCreate, TaskUpdate
from app.services.exceptions import (
    ClientNotFound,
    DealNotFound,
    TaskNotFound,
    TaskValidationError,
)


async def validate_task_links(
    session: AsyncSession,
    owner_id: int,
    client_id: int | None,
    deal_id: int | None,
) -> int | None:
    """
    Проверяет принадлежность клиента и сделки владельцу.

    Если указана сделка, а клиент не указан,
    возвращает ID клиента, связанного со сделкой.
    """

    if client_id is not None:
        client = await get_client_by_id(
            session,
            client_id,
            owner_id,
        )

        if client is None:
            raise ClientNotFound()

    if deal_id is not None:
        deal = await get_deal_by_id(
            session,
            deal_id,
            owner_id,
        )

        if deal is None:
            raise DealNotFound()

        deal_client = await get_client_by_id(
            session,
            deal.client_id,
            owner_id,
        )

        if deal_client is None:
            raise ClientNotFound()

        if client_id is None:
            client_id = deal.client_id

        elif deal.client_id != client_id:
            raise TaskValidationError(
                "Task client must match the deal client"
            )

    return client_id


def validate_reminder_schedule(
    due_at: datetime | None,
    reminder_at: datetime | None,
) -> None:
    if (
        due_at is not None
        and reminder_at is not None
        and reminder_at > due_at
    ):
        raise TaskValidationError(
            "Reminder cannot be later than the due date"
        )


async def create_task(
    session: AsyncSession,
    owner_id: int,
    task_data: TaskCreate,
) -> Task:
    try:
        data: dict[str, Any] = task_data.model_dump()

        data["client_id"] = await validate_task_links(
            session,
            owner_id,
            data["client_id"],
            data["deal_id"],
        )

        validate_reminder_schedule(
            data["due_at"],
            data["reminder_at"],
        )

        if data["status"] == "completed":
            data["completed_at"] = datetime.now(timezone.utc)

        task = await create_task_record(
            session,
            owner_id,
            data,
        )

        await session.commit()

        return task

    except Exception:
        await session.rollback()
        raise


async def get_task(
    session: AsyncSession,
    task_id: int,
    owner_id: int,
) -> Task:
    task = await get_task_by_id(
        session,
        task_id,
        owner_id,
    )

    if task is None:
        raise TaskNotFound()

    return task


async def list_tasks(
    session: AsyncSession,
    owner_id: int,
    client_id: int | None = None,
    deal_id: int | None = None,
    status: str | None = None,
    priority: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Task]:

    if client_id is not None or deal_id is not None:
        await validate_task_links(
            session,
            owner_id,
            client_id,
            deal_id,
        )

    return await get_task_records(
        session,
        owner_id,
        client_id,
        deal_id,
        status,
        priority,
        limit,
        offset,
    )


async def update_task(
    session: AsyncSession,
    task_id: int,
    owner_id: int,
    task_data: TaskUpdate,
) -> Task:
    try:
        task = await get_task(
            session,
            task_id,
            owner_id,
        )

        data = task_data.model_dump(exclude_unset=True)

        effective_deal_id = data.get(
            "deal_id",
            task.deal_id,
        )

        if "client_id" in data:
            effective_client_id = data["client_id"]
        elif "deal_id" in data and data["deal_id"] is not None:
            # При смене сделки определяем клиента по новой сделке.
            effective_client_id = None
        else:
            effective_client_id = task.client_id

        # Не разрешаем разорвать связь задачи со сделкой
        # через очистку client_id, пока deal_id остаётся заданным.
        if (
            "client_id" in data
            and data["client_id"] is None
            and effective_deal_id is not None
        ):
            raise TaskValidationError(
                "Clear deal_id before clearing client_id"
            )

        validated_client_id = await validate_task_links(
            session,
            owner_id,
            effective_client_id,
            effective_deal_id,
        )

        # При смене сделки автоматически обновляем клиента,
        # если client_id не был явно передан.
        if (
            "deal_id" in data
            and data["deal_id"] is not None
            and "client_id" not in data
        ):
            data["client_id"] = validated_client_id

        effective_due_at = data.get(
            "due_at",
            task.due_at,
        )

        effective_reminder_at = data.get(
            "reminder_at",
            task.reminder_at,
        )

        validate_reminder_schedule(
            effective_due_at,
            effective_reminder_at,
        )

        # При смене времени напоминания старая отметка сбрасывается.
        if (
            "reminder_at" in data
            and data["reminder_at"] != task.reminder_at
        ):
            data["reminder_sent_at"] = None

        # Автоматически управляем временем завершения.
        new_status = data.get("status", task.status)

        if new_status == "completed":
            if task.completed_at is None:
                data["completed_at"] = datetime.now(timezone.utc)

        elif "status" in data:
            data["completed_at"] = None

        if data:
            task = await update_task_record(
                session,
                task,
                data,
            )

        await session.commit()

        return task

    except Exception:
        await session.rollback()
        raise


async def delete_task(
    session: AsyncSession,
    task_id: int,
    owner_id: int,
) -> None:
    try:
        task = await get_task(
            session,
            task_id,
            owner_id,
        )

        await delete_task_record(
            session,
            task,
        )

        await session.commit()

    except Exception:
        await session.rollback()
        raise
