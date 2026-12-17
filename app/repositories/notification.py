from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification


async def get_notifications(
    session: AsyncSession,
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    unread_only: bool = False,
) -> list[Notification]:
    statement = select(Notification).where(
        Notification.user_id == user_id,
    )

    if unread_only:
        statement = statement.where(Notification.read_at.is_(None))

    statement = (
        statement
        .order_by(
            Notification.created_at.desc(),
            Notification.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    result = await session.execute(statement)
    return list(result.scalars().all())


async def count_unread_notifications(
    session: AsyncSession,
    user_id: int,
) -> int:
    statement = (
        select(func.count(Notification.id))
        .where(
            Notification.user_id == user_id,
            Notification.read_at.is_(None),
        )
    )

    result = await session.execute(statement)
    return result.scalar_one()


async def get_notification_by_id(
    session: AsyncSession,
    notification_id: int,
    user_id: int,
) -> Notification | None:
    statement = select(Notification).where(
        Notification.id == notification_id,
        Notification.user_id == user_id,
    )

    result = await session.execute(statement)
    return result.scalar_one_or_none()


async def mark_notification_as_read(
    session: AsyncSession,
    notification: Notification,
    read_at: datetime,
) -> Notification:
    if notification.read_at is None:
        notification.read_at = read_at
        await session.flush()

    return notification


async def mark_all_notifications_as_read(
    session: AsyncSession,
    user_id: int,
    read_at: datetime,
) -> int:
    statement = (
        update(Notification)
        .where(
            Notification.user_id == user_id,
            Notification.read_at.is_(None),
        )
        .values(read_at=read_at)
    )

    result = await session.execute(statement)
    return result.rowcount or 0


async def delete_notification(
    session: AsyncSession,
    notification: Notification,
) -> None:
    await session.delete(notification)
    await session.flush()
