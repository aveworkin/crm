from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.deal import Deal
from app.repositories.client import get_client_by_id
from app.repositories.deal import (
    create_deal as create_deal_record,
    delete_deal as delete_deal_record,
    get_deal_by_id,
    get_deals as get_deal_records,
    update_deal as update_deal_record,
)
from app.schemas.deal import DealCreate, DealUpdate
from app.services.exceptions import ClientNotFound, DealNotFound


async def create_deal(
    session: AsyncSession,
    owner_id: int,
    deal_data: DealCreate,
) -> Deal:
    try:
        client = await get_client_by_id(
            session,
            deal_data.client_id,
            owner_id,
        )

        if client is None:
            raise ClientNotFound()

        data: dict[str, Any] = deal_data.model_dump()

        deal = await create_deal_record(
            session,
            owner_id,
            data,
        )

        await session.commit()

        return deal

    except Exception:
        await session.rollback()
        raise


async def get_deal(
    session: AsyncSession,
    deal_id: int,
    owner_id: int,
) -> Deal:
    deal = await get_deal_by_id(
        session,
        deal_id,
        owner_id,
    )

    if deal is None:
        raise DealNotFound()

    return deal


async def list_deals(
    session: AsyncSession,
    owner_id: int,
    client_id: int | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Deal]:

    if client_id is not None:
        client = await get_client_by_id(
            session,
            client_id,
            owner_id,
        )

        if client is None:
            raise ClientNotFound()

    return await get_deal_records(
        session,
        owner_id,
        client_id,
        status,
        limit,
        offset,
    )


async def update_deal(
    session: AsyncSession,
    deal_id: int,
    owner_id: int,
    deal_data: DealUpdate,
) -> Deal:
    try:
        deal = await get_deal(
            session,
            deal_id,
            owner_id,
        )

        data = deal_data.model_dump(exclude_unset=True)

        if "client_id" in data:
            client = await get_client_by_id(
                session,
                data["client_id"],
                owner_id,
            )

            if client is None:
                raise ClientNotFound()

        if data:
            deal = await update_deal_record(
                session,
                deal,
                data,
            )

        await session.commit()

        return deal

    except Exception:
        await session.rollback()
        raise


async def delete_deal(
    session: AsyncSession,
    deal_id: int,
    owner_id: int,
) -> None:
    try:
        deal = await get_deal(
            session,
            deal_id,
            owner_id,
        )

        await delete_deal_record(
            session,
            deal,
        )

        await session.commit()

    except Exception:
        await session.rollback()
        raise
