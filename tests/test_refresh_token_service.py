import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.refresh_tokens import hash_refresh_token
from app.models.refresh_token import RefreshToken
from app.repositories.refresh_token import get_by_hash
from app.schemas.user import UserCreate
from app.services.exceptions import (
    InvalidRefreshToken,
    RefreshTokenReuseDetected,
)
from app.services.refresh_token import (
    issue_refresh_token,
    rotate_refresh_token,
)
from app.services.user import register_user


async def create_test_user(
    session: AsyncSession
):
    return await register_user(
        session,
        UserCreate(
            email="refresh-test@example.com",
            password="StrongPass123!"
        )
    )


async def test_issue_refresh_token(
    db_session: AsyncSession
) -> None:
    user = await create_test_user(db_session)

    raw_token = await issue_refresh_token(
        db_session,
        user_id=user.id
    )

    token_hash = hash_refresh_token(raw_token)

    stored_token = await get_by_hash(
        db_session,
        token_hash
    )

    assert stored_token is not None
    assert stored_token.user_id == user.id
    assert stored_token.token_hash == token_hash
    assert stored_token.token_hash != raw_token

    assert len(stored_token.token_hash) == 64
    assert stored_token.revoked_at is None
    assert stored_token.family_id is not None


async def test_rotate_refresh_token(
    db_session: AsyncSession
) -> None:
    user = await create_test_user(db_session)

    old_token = await issue_refresh_token(
        db_session,
        user_id=user.id
    )

    old_record = await get_by_hash(
        db_session,
        hash_refresh_token(old_token)
    )

    assert old_record is not None

    family_id = old_record.family_id

    new_token, rotated_user_id = await rotate_refresh_token(
        db_session,
        old_token
    )

    assert rotated_user_id == user.id

    new_record = await get_by_hash(
        db_session,
        hash_refresh_token(new_token)
    )

    assert new_token != old_token
    assert old_record.revoked_at is not None
    assert new_record is not None
    assert new_record.revoked_at is None
    assert new_record.family_id == family_id
    assert new_record.user_id == user.id


async def test_reuse_revoked_token_revokes_family(
    db_session: AsyncSession
) -> None:
    user = await create_test_user(db_session)

    old_token = await issue_refresh_token(
        db_session,
        user_id=user.id
    )

    old_record = await get_by_hash(
        db_session,
        hash_refresh_token(old_token)
    )

    assert old_record is not None

    family_id = old_record.family_id

    new_token, rotated_user_id = await rotate_refresh_token(
        db_session,
        old_token
    )

    assert rotated_user_id == user.id

    with pytest.raises(RefreshTokenReuseDetected):
        await rotate_refresh_token(
            db_session,
            old_token
        )

    statement = select(RefreshToken).where(
        RefreshToken.family_id == family_id
    )

    result = await db_session.execute(statement)
    family_tokens = result.scalars().all()

    assert len(family_tokens) == 2

    assert all(
        token.revoked_at is not None
        for token in family_tokens
    )


async def test_rotate_unknown_token(
    db_session: AsyncSession
) -> None:
    with pytest.raises(InvalidRefreshToken):
        await rotate_refresh_token(
            db_session,
            "unknown-refresh-token"
        )
