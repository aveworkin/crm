from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.user import User
from app.repositories.user import create, get_by_email
from app.schemas.user import UserCreate
from app.services.exceptions import UserAlreadyExists


async def register_user(
    session: AsyncSession,
    user_data: UserCreate
) -> User:

    email = str(user_data.email)

    existing_user = await get_by_email(
        session,
        email
    )

    if existing_user is not None:
        raise UserAlreadyExists(
            f"User with email {email} already exists"
        )

    password_hash = hash_password(user_data.password)

    user = await create(
        session,
        email=email,
        password_hash=password_hash
    )

    await session.commit()

    return user
