from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification
from app.repositories.notification import (
    count_unread_notifications,
    delete_notification as delete_notification_record,
    get_notification_by_id,
    get_notifications as get_notification_records,
    mark_all_notifications_as_read,
    mark_notification_as_read,
)
from app.services.exceptions import NotificationNotFound


async def list_notifications(
    session: AsyncSession,
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    unread_only: bool = False,
) -> list[Notification]:
    return await get_notification_records(
        session=session,
        user_id=user_id,
        limit=limit,
        offset=offset,
        unread_only=unread_only,
    )


async def get_unread_count(
    session: AsyncSession,
    user_id: int,
) -> int:
    return await count_unread_notifications(
        session=session,
        user_id=user_id,
    )


async def mark_notification_read(
    session: AsyncSession,
    notification_id: int,
    user_id: int,
) -> Notification:
    try:
        notification = await get_notification_by_id(
            session=session,
            notification_id=notification_id,
            user_id=user_id,
        )

        if notification is None:
            raise NotificationNotFound()

        notification = await mark_notification_as_read(
            session=session,
            notification=notification,
            read_at=datetime.now(timezone.utc),
        )

        await session.commit()
        return notification

    except Exception:
        await session.rollback()
        raise


async def mark_all_notifications_read(
    session: AsyncSession,
    user_id: int,
) -> int:
    try:
        updated_count = await mark_all_notifications_as_read(
            session=session,
            user_id=user_id,
            read_at=datetime.now(timezone.utc),
        )

        await session.commit()
        return updated_count

    except Exception:
        await session.rollback()
        raise


async def delete_notification(
    session: AsyncSession,
    notification_id: int,
    user_id: int,
) -> None:
    try:
        notification = await get_notification_by_id(
            session=session,
            notification_id=notification_id,
            user_id=user_id,
        )

        if notification is None:
            raise NotificationNotFound()

        await delete_notification_record(
            session=session,
            notification=notification,
        )

        await session.commit()

    except Exception:
        await session.rollback()
        raise
