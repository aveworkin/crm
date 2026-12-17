from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.refresh_tokens import (
    create_refresh_token as generate_token,
    hash_refresh_token,
)
from app.repositories.refresh_token import (
    create_refresh_token as save_token,
    get_by_hash,
    revoke_family,
    revoke_token,
)
from app.services.exceptions import (
    InvalidRefreshToken,
    RefreshTokenReuseDetected,
)


async def _store_refresh_token(
    session: AsyncSession,
    user_id: int,
    family_id: str | None = None
) -> str:

    raw_token = generate_token()
    token_hash = hash_refresh_token(raw_token)

    expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.refresh_token_expire_days
    )

    token_family = family_id or str(uuid4())

    await save_token(
        session=session,
        user_id=user_id,
        token_hash=token_hash,
        family_id=token_family,
        expires_at=expires_at
    )

    return raw_token


async def issue_refresh_token(
    session: AsyncSession,
    user_id: int,
    family_id: str | None = None
) -> str:

    try:
        raw_token = await _store_refresh_token(
            session,
            user_id,
            family_id
        )

        await session.commit()

        return raw_token

    except Exception:
        await session.rollback()
        raise


async def rotate_refresh_token(
    session: AsyncSession,
    raw_token: str
) -> tuple[str, int]:

    try:
        token_hash = hash_refresh_token(raw_token)

        stored_token = await get_by_hash(
            session,
            token_hash
        )

        if stored_token is None:
            raise InvalidRefreshToken("Invalid refresh token")

        if stored_token.revoked_at is not None:
            await revoke_family(
                session,
                stored_token.family_id
            )

            await session.commit()

            raise RefreshTokenReuseDetected(
                "Refresh token reuse detected"
            )

        if stored_token.expires_at <= datetime.now(timezone.utc):
            raise InvalidRefreshToken("Refresh token expired")

        user_id = stored_token.user_id
        family_id = stored_token.family_id

        await revoke_token(
            session,
            stored_token
        )

        new_token = await _store_refresh_token(
            session,
            user_id,
            family_id
        )

        await session.commit()

        return new_token, user_id

    except RefreshTokenReuseDetected:
        raise

    except Exception:
        await session.rollback()
        raise


async def revoke_refresh_token(
    session: AsyncSession,
    raw_token: str
) -> None:

    try:
        token_hash = hash_refresh_token(raw_token)

        stored_token = await get_by_hash(
            session,
            token_hash
        )

        if stored_token is None:
            await session.rollback()
            return

        if stored_token.revoked_at is not None:
            await session.rollback()
            return

        await revoke_token(
            session,
            stored_token
        )

        await session.commit()

    except Exception:
        await session.rollback()
        raise


async def revoke_refresh_token(
    session: AsyncSession,
    raw_token: str
) -> None:

    try:
        token_hash = hash_refresh_token(raw_token)

        stored_token = await get_by_hash(
            session,
            token_hash
        )

        if stored_token is None or stored_token.revoked_at is not None:
            await session.rollback()
            return

        await revoke_token(session, stored_token)

        await session.commit()

    except Exception:
        await session.rollback()
        raise
