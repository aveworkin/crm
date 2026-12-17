import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_password
from app.schemas.user import UserCreate
from app.services.exceptions import UserAlreadyExists
from app.services.user import register_user


async def test_register_user(db_session: AsyncSession) -> None:
    user_data = UserCreate(
        email="test@example.com",
        password="StrongPass123!"
    )

    user = await register_user(
        db_session,
        user_data
    )

    assert user.id is not None
    assert user.email == "test@example.com"

    assert user.password_hash != user_data.password
    assert user.password_hash.startswith("$argon2id$")

    assert verify_password(
        user_data.password,
        user.password_hash
    )


async def test_register_user_with_existing_email(
    db_session: AsyncSession
) -> None:
    user_data = UserCreate(
        email="duplicate@example.com",
        password="StrongPass123!"
    )

    await register_user(db_session, user_data)

    with pytest.raises(UserAlreadyExists):
        await register_user(db_session, user_data)
