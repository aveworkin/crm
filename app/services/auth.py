from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_password
from app.models.user import User
from app.repositories.user import get_by_email
from app.services.exceptions import InvalidCredentials


async def authenticate_user(
    session: AsyncSession,
    email: str,
    password: str
) -> User:

    user = await get_by_email(session, email)

    if user is None or user.deleted_at is not None:
        raise InvalidCredentials("Incorrect email or password")

    if not verify_password(password, user.password_hash):
        raise InvalidCredentials("Incorrect email or password")

    return user
