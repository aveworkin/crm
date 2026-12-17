from datetime import datetime, timedelta, timezone

import pytest

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.task import Task
from app.models.notification import Notification

from app.tasks.reminders import _process_due_reminders


async def create_reminder_task(
    session: AsyncSession,
    email: str,
) -> Task:
    user = User(
        email=email,
        password_hash="test-password-hash",
    )

    session.add(user)
    await session.flush()

    task = Task(
        owner_id=user.id,
        title="Prepare monthly report",
        status="todo",
        priority="high",
        reminder_at=datetime.now(timezone.utc) - timedelta(minutes=5),
    )

    session.add(task)
    await session.flush()

    return task


async def count_notifications(
    session: AsyncSession,
    task_id: int,
) -> int:
    result = await session.execute(
        select(func.count(Notification.id)).where(
            Notification.task_id == task_id
        )
    )

    return result.scalar_one()


async def test_process_due_reminders_creates_notification(
    db_session: AsyncSession,
) -> None:
    task = await create_reminder_task(
        db_session,
        "reminder-create@example.com",
    )
    task_id = task.id

    result = await _process_due_reminders(db_session)

    assert result == {
        "processed": 1,
        "notifications_created": 1,
    }

    assert await count_notifications(db_session, task_id) == 1

    await db_session.refresh(task)

    assert task.reminder_sent_at is not None


async def test_process_due_reminders_does_not_duplicate_notification(
    db_session: AsyncSession,
) -> None:
    task = await create_reminder_task(
        db_session,
        "reminder-duplicate@example.com",
    )
    task_id = task.id

    # Первичная обработка.
    first_result = await _process_due_reminders(db_session)

    assert first_result["notifications_created"] == 1

    # Повторный запуск не должен создать дубликат.
    second_result = await _process_due_reminders(db_session)

    assert second_result == {
        "processed": 0,
        "notifications_created": 0,
    }

    assert await count_notifications(db_session, task_id) == 1
