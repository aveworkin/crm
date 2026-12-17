import os

from collections.abc import AsyncIterator

import pytest_asyncio

from sqlalchemy import delete
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.models.task import Task
from app.models.deal import Deal
from app.models.client import Client
from app.models.user import User


TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://crm:crm@localhost:5433/crm_test"
)

database_name = make_url(TEST_DATABASE_URL).database

if database_name != "crm_test":
    raise RuntimeError(
        "Tests are allowed to use only the crm_test database!"
    )


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(TEST_DATABASE_URL)

    session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False
    )

    try:
        async with session_factory() as session:
            try:
                await session.execute(delete(Task))
                await session.execute(delete(Deal))
                await session.execute(delete(Client))
                await session.execute(delete(User))
                await session.commit()

                yield session

            finally:
                await session.execute(delete(Task))
                await session.execute(delete(Deal))
                await session.execute(delete(Client))
                await session.execute(delete(User))
                await session.commit()

    finally:
        await engine.dispose()
