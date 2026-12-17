import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.user import UserCreate
from app.services.auth import authenticate_user
from app.services.exceptions import InvalidCredentials
from app.services.user import register_user


async def test_authenticate_user_success(
    db_session: AsyncSession
) -> None:
    user_data = UserCreate(
        email="auth-test@example.com",
        password="StrongPass123!"
    )

    registered_user = await register_user(
        db_session,
        user_data
    )

    authenticated_user = await authenticate_user(
        db_session,
        email="auth-test@example.com",
        password="StrongPass123!"
    )

    assert authenticated_user.id == registered_user.id
    assert authenticated_user.email == user_data.email


async def test_authenticate_user_wrong_password(
    db_session: AsyncSession
) -> None:
    user_data = UserCreate(
        email="wrong-password@example.com",
        password="StrongPass123!"
    )

    await register_user(db_session, user_data)

    with pytest.raises(InvalidCredentials):
        await authenticate_user(
            db_session,
            email="wrong-password@example.com",
            password="WrongPass123!"
        )


async def test_authenticate_user_not_found(
    db_session: AsyncSession
) -> None:
    with pytest.raises(InvalidCredentials):
        await authenticate_user(
            db_session,
            email="unknown@example.com",
            password="StrongPass123!"
        )
