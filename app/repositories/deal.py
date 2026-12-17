from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.deal import Deal


async def create_deal(
    session: AsyncSession,
    owner_id: int,
    deal_data: dict[str, Any],
) -> Deal:
    deal = Deal(
        owner_id=owner_id,
        **deal_data,
    )

    session.add(deal)
    await session.flush()
    await session.refresh(deal)

    return deal


async def get_deal_by_id(
    session: AsyncSession,
    deal_id: int,
    owner_id: int,
) -> Deal | None:
    statement = select(Deal).where(
        Deal.id == deal_id,
        Deal.owner_id == owner_id,
    )

    result = await session.execute(statement)

    return result.scalar_one_or_none()


async def get_deals(
    session: AsyncSession,
    owner_id: int,
    client_id: int | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Deal]:
    statement = select(Deal).where(
        Deal.owner_id == owner_id,
    )

    if client_id is not None:
        statement = statement.where(
            Deal.client_id == client_id,
        )

    if status is not None:
        statement = statement.where(
            Deal.status == status,
        )

    statement = (
        statement
        .order_by(Deal.created_at.desc(), Deal.id.desc())
        .limit(limit)
        .offset(offset)
    )

    result = await session.execute(statement)

    return list(result.scalars().all())


async def update_deal(
    session: AsyncSession,
    deal: Deal,
    deal_data: dict[str, Any],
) -> Deal:
    for field, value in deal_data.items():
        setattr(deal, field, value)

    await session.flush()
    await session.refresh(deal)

    return deal


async def delete_deal(
    session: AsyncSession,
    deal: Deal,
) -> None:
    await session.delete(deal)
    await session.flush()
