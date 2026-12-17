from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.dependencies import get_current_user
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import (
    NotificationRead,
    NotificationsMarkedRead,
    UnreadNotificationCount,
)
from app.services.notification import (
    delete_notification as delete_notification_service,
    get_unread_count,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)


router = APIRouter(
    prefix="/notifications",
    tags=["notifications"],
)


@router.get(
    "/",
    response_model=list[NotificationRead],
)
async def read_notifications(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    unread_only: bool = False,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[Notification]:
    return await list_notifications(
        session=session,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        unread_only=unread_only,
    )


@router.get(
    "/unread-count",
    response_model=UnreadNotificationCount,
)
async def read_unread_count(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict[str, int]:
    count = await get_unread_count(
        session=session,
        user_id=current_user.id,
    )
    return {"unread_count": count}


@router.patch(
    "/read-all",
    response_model=NotificationsMarkedRead,
)
async def read_all_notifications(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict[str, int]:
    updated_count = await mark_all_notifications_read(
        session=session,
        user_id=current_user.id,
    )
    return {"updated_count": updated_count}


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationRead,
)
async def read_notification(
    notification_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Notification:
    return await mark_notification_read(
        session=session,
        notification_id=notification_id,
        user_id=current_user.id,
    )


@router.delete(
    "/{notification_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def remove_notification(
    notification_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    await delete_notification_service(
        session=session,
        notification_id=notification_id,
        user_id=current_user.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
