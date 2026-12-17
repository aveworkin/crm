from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def get_by_email(
    session: AsyncSession,
    email: str
) -> User | None:
    statement = select(User).where(User.email == email)

    result = await session.execute(statement)

    return result.scalar_one_or_none()


async def create(
    session: AsyncSession,
    email: str,
    password_hash: str
) -> User:
    user = User(
        email=email,
        password_hash=password_hash
    )

    session.add(user)

    await session.flush()
    await session.refresh(user)

    return user


async def get_by_id(
    session: AsyncSession,
    user_id: int
) -> User | None:
    statement = select(User).where(User.id == user_id)

    result = await session.execute(statement)

    return result.scalar_one_or_none()
