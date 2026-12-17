from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task


async def create_task(
    session: AsyncSession,
    owner_id: int,
    task_data: dict[str, Any],
) -> Task:
    task = Task(
        owner_id=owner_id,
        **task_data,
    )

    session.add(task)
    await session.flush()
    await session.refresh(task)

    return task


async def get_task_by_id(
    session: AsyncSession,
    task_id: int,
    owner_id: int,
) -> Task | None:
    statement = select(Task).where(
        Task.id == task_id,
        Task.owner_id == owner_id,
    )

    result = await session.execute(statement)

    return result.scalar_one_or_none()


async def get_tasks(
    session: AsyncSession,
    owner_id: int,
    client_id: int | None = None,
    deal_id: int | None = None,
    status: str | None = None,
    priority: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Task]:
    statement = select(Task).where(
        Task.owner_id == owner_id,
    )

    if client_id is not None:
        statement = statement.where(
            Task.client_id == client_id,
        )

    if deal_id is not None:
        statement = statement.where(
            Task.deal_id == deal_id,
        )

    if status is not None:
        statement = statement.where(
            Task.status == status,
        )

    if priority is not None:
        statement = statement.where(
            Task.priority == priority,
        )

    statement = (
        statement
        .order_by(Task.created_at.desc(), Task.id.desc())
        .limit(limit)
        .offset(offset)
    )

    result = await session.execute(statement)

    return list(result.scalars().all())


async def update_task(
    session: AsyncSession,
    task: Task,
    task_data: dict[str, Any],
) -> Task:
    for field, value in task_data.items():
        setattr(task, field, value)

    await session.flush()
    await session.refresh(task)

    return task


async def delete_task(
    session: AsyncSession,
    task: Task,
) -> None:
    await session.delete(task)
    await session.flush()


async def get_pending_reminders(
    session: AsyncSession,
    now: datetime,
    limit: int = 100,
) -> list[Task]:
    statement = (
        select(Task)
        .where(
            Task.reminder_at.is_not(None),
            Task.reminder_at <= now,
            Task.reminder_sent_at.is_(None),
            Task.status.in_(("todo", "in_progress")),
        )
        .order_by(Task.reminder_at.asc(), Task.id.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )

    result = await session.execute(statement)

    return list(result.scalars().all())


async def mark_reminder_sent(
    session: AsyncSession,
    task: Task,
    sent_at: datetime,
) -> None:
    task.reminder_sent_at = sent_at
    await session.flush()
