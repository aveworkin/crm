from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token import RefreshToken


async def create_refresh_token(
    session: AsyncSession,
    user_id: int,
    token_hash: str,
    family_id: str,
    expires_at: datetime
) -> RefreshToken:

    refresh_token = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        family_id=family_id,
        expires_at=expires_at
    )

    session.add(refresh_token)

    await session.flush()
    await session.refresh(refresh_token)

    return refresh_token


async def get_by_hash(
    session: AsyncSession,
    token_hash: str
) -> RefreshToken | None:

    statement = (
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )

    result = await session.execute(statement)

    return result.scalar_one_or_none()


async def revoke_token(
    session: AsyncSession,
    refresh_token: RefreshToken
) -> None:

    if refresh_token.revoked_at is None:
        refresh_token.revoked_at = datetime.now(timezone.utc)

        await session.flush()


async def revoke_family(
    session: AsyncSession,
    family_id: str
) -> None:

    statement = (
        update(RefreshToken)
        .where(
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None)
        )
        .values(revoked_at=datetime.now(timezone.utc))
    )

    await session.execute(statement)
