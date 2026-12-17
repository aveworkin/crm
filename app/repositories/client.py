from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client import Client


async def create_client(
    session: AsyncSession,
    owner_id: int,
    client_data: dict[str, Any],
) -> Client:
    client = Client(
        owner_id=owner_id,
        **client_data,
    )

    session.add(client)
    await session.flush()
    await session.refresh(client)

    return client


async def get_client_by_id(
    session: AsyncSession,
    client_id: int,
    owner_id: int,
) -> Client | None:
    statement = select(Client).where(
        Client.id == client_id,
        Client.owner_id == owner_id,
    )

    result = await session.execute(statement)

    return result.scalar_one_or_none()


async def get_clients(
    session: AsyncSession,
    owner_id: int,
    limit: int = 50,
    offset: int = 0,
) -> list[Client]:
    statement = (
        select(Client)
        .where(Client.owner_id == owner_id)
        .order_by(Client.created_at.desc(), Client.id.desc())
        .limit(limit)
        .offset(offset)
    )

    result = await session.execute(statement)

    return list(result.scalars().all())


async def update_client(
    session: AsyncSession,
    client: Client,
    client_data: dict[str, Any],
) -> Client:
    for field, value in client_data.items():
        setattr(client, field, value)

    await session.flush()
    await session.refresh(client)

    return client


async def delete_client(
    session: AsyncSession,
    client: Client,
) -> None:
    await session.delete(client)
    await session.flush()
