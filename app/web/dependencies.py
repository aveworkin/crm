from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.models.user import User
from app.repositories.user import get_by_id


async def get_web_current_user(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> User:
    user_id = request.session.get("user_id")

    if not isinstance(user_id, int) or user_id <= 0:
        raise HTTPException(
            status_code=303,
            headers={"Location": "/login"},
        )

    user = await get_by_id(session, user_id)

    if user is None or user.deleted_at is not None:
        request.session.clear()
        raise HTTPException(
            status_code=303,
            headers={"Location": "/login"},
        )

    return user
