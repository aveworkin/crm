from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client import Client
from app.repositories.client import (
    create_client as create_client_record,
    delete_client as delete_client_record,
    get_client_by_id,
    get_clients as get_client_records,
    update_client as update_client_record,
)
from app.schemas.client import ClientCreate, ClientUpdate
from app.services.exceptions import ClientNotFound


async def create_client(
    session: AsyncSession,
    owner_id: int,
    client_data: ClientCreate,
) -> Client:
    try:
        data: dict[str, Any] = client_data.model_dump()

        if data["email"] is not None:
            data["email"] = str(data["email"])

        client = await create_client_record(
            session,
            owner_id,
            data,
        )

        await session.commit()

        return client

    except Exception:
        await session.rollback()
        raise


async def get_client(
    session: AsyncSession,
    client_id: int,
    owner_id: int,
) -> Client:
    client = await get_client_by_id(
        session,
        client_id,
        owner_id,
    )

    if client is None:
        raise ClientNotFound()

    return client


async def list_clients(
    session: AsyncSession,
    owner_id: int,
    limit: int = 50,
    offset: int = 0,
) -> list[Client]:
    return await get_client_records(
        session,
        owner_id,
        limit,
        offset,
    )


async def update_client(
    session: AsyncSession,
    client_id: int,
    owner_id: int,
    client_data: ClientUpdate,
) -> Client:
    try:
        client = await get_client(
            session,
            client_id,
            owner_id,
        )

        data = client_data.model_dump(exclude_unset=True)

        if data.get("email") is not None:
            data["email"] = str(data["email"])

        if data:
            client = await update_client_record(
                session,
                client,
                data,
            )

        await session.commit()

        return client

    except Exception:
        await session.rollback()
        raise


async def delete_client(
    session: AsyncSession,
    client_id: int,
    owner_id: int,
) -> None:
    try:
        client = await get_client(
            session,
            client_id,
            owner_id,
        )

        await delete_client_record(
            session,
            client,
        )

        await session.commit()

    except Exception:
        await session.rollback()
        raise
