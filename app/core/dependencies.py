from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from jwt.exceptions import InvalidTokenError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.tokens import decode_access_token
from app.models.user import User
from app.repositories.user import get_by_id


bearer_scheme = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"}
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    session: AsyncSession = Depends(get_session)
) -> User:

    if credentials is None:
        raise unauthorized()

    try:
        payload = decode_access_token(credentials.credentials)

        user_id = int(payload["sub"])

        if user_id <= 0:
            raise ValueError("Invalid user ID")

    except (InvalidTokenError, KeyError, TypeError, ValueError):
        raise unauthorized() from None

    user = await get_by_id(session, user_id)

    if user is None or user.deleted_at is not None:
        raise unauthorized()

    return user
