import asyncio
from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.celery_app import celery_app
from app.core.config import settings

# Register all ORM models and their foreign-key targets.
from app.models.user import User as _User
from app.models.refresh_token import RefreshToken as _RefreshToken
from app.models.client import Client as _Client
from app.models.deal import Deal as _Deal
from app.models.task import Task as _Task
from app.models.notification import Notification

from app.repositories.task import (
    get_pending_reminders,
    mark_reminder_sent,
)


async def _process_due_reminders(
    session: AsyncSession,
) -> dict[str, int]:
    now = datetime.now(timezone.utc)

    try:
        tasks = await get_pending_reminders(
            session=session,
            now=now,
            limit=100,
        )

        notifications_created = 0

        for task in tasks:
            statement = (
                insert(Notification)
                .values(
                    user_id=task.owner_id,
                    task_id=task.id,
                    title="Напоминание о задаче",
                    message=(
                        f"Наступило время выполнить задачу: {task.title}"
                    ),
                    reminder_at=task.reminder_at,
                )
                .on_conflict_do_nothing(
                    constraint="uq_notifications_task_reminder"
                )
            )

            result = await session.execute(statement)

            if result.rowcount:
                notifications_created += 1

            await mark_reminder_sent(
                session=session,
                task=task,
                sent_at=now,
            )

        await session.commit()

        return {
            "processed": len(tasks),
            "notifications_created": notifications_created,
        }

    except Exception:
        await session.rollback()
        raise


@celery_app.task(name="app.tasks.reminders.process_due_reminders")
def process_due_reminders():

    async def run():
        engine = create_async_engine(
            settings.database_url,
            poolclass=NullPool,
        )

        session_factory = async_sessionmaker(
            engine,
            expire_on_commit=False,
        )

        try:
            async with session_factory() as session:
                return await _process_due_reminders(session)
        finally:
            await engine.dispose()

    return asyncio.run(run())
