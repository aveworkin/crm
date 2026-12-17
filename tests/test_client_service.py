import pytest

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.schemas.client import ClientCreate, ClientUpdate
from app.services.client import (
    create_client,
    delete_client,
    get_client,
    list_clients,
    update_client,
)
from app.services.exceptions import ClientNotFound


async def create_test_user(
    session: AsyncSession,
    email: str,
) -> User:
    user = User(
        email=email,
        password_hash="test-password-hash",
    )

    session.add(user)
    await session.commit()
    await session.refresh(user)

    return user


async def test_create_and_get_client(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "owner@example.com",
    )

    client = await create_client(
        db_session,
        owner.id,
        ClientCreate(
            name="John Smith",
            email="john@example.com",
            phone="+31612345678",
            company="Example Ltd",
            notes="First contact",
        ),
    )

    assert client.id is not None
    assert client.owner_id == owner.id
    assert client.name == "John Smith"
    assert client.email == "john@example.com"
    assert client.phone == "+31612345678"
    assert client.company == "Example Ltd"
    assert client.notes == "First contact"
    assert client.created_at is not None
    assert client.updated_at is not None

    retrieved = await get_client(
        db_session,
        client.id,
        owner.id,
    )

    assert retrieved.id == client.id


async def test_list_clients_filters_by_owner_and_paginates(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "first-owner@example.com",
    )

    another_owner = await create_test_user(
        db_session,
        "second-owner@example.com",
    )

    first = await create_client(
        db_session,
        owner.id,
        ClientCreate(name="Client One"),
    )

    second = await create_client(
        db_session,
        owner.id,
        ClientCreate(name="Client Two"),
    )

    third = await create_client(
        db_session,
        owner.id,
        ClientCreate(name="Client Three"),
    )

    await create_client(
        db_session,
        another_owner.id,
        ClientCreate(name="Foreign Client"),
    )

    clients = await list_clients(
        db_session,
        owner.id,
    )

    assert len(clients) == 3
    assert {client.id for client in clients} == {
        first.id,
        second.id,
        third.id,
    }

    page = await list_clients(
        db_session,
        owner.id,
        limit=1,
        offset=1,
    )

    assert len(page) == 1
    assert page[0].id == clients[1].id


async def test_get_client_rejects_missing_and_foreign_clients(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "real-owner@example.com",
    )

    another_owner = await create_test_user(
        db_session,
        "other-owner@example.com",
    )

    client = await create_client(
        db_session,
        owner.id,
        ClientCreate(name="Private Client"),
    )

    with pytest.raises(ClientNotFound):
        await get_client(
            db_session,
            client.id,
            another_owner.id,
        )

    with pytest.raises(ClientNotFound):
        await get_client(
            db_session,
            999999,
            owner.id,
        )


async def test_update_client_supports_partial_updates_and_clearing(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "update-owner@example.com",
    )

    client = await create_client(
        db_session,
        owner.id,
        ClientCreate(
            name="Original Name",
            email="original@example.com",
            phone="+31611111111",
        ),
    )

    updated = await update_client(
        db_session,
        client.id,
        owner.id,
        ClientUpdate(
            email="updated@example.com",
            phone=None,
        ),
    )

    assert updated.name == "Original Name"
    assert updated.email == "updated@example.com"
    assert updated.phone is None

    cleared = await update_client(
        db_session,
        client.id,
        owner.id,
        ClientUpdate(email=None),
    )

    assert cleared.email is None

    unchanged = await update_client(
        db_session,
        client.id,
        owner.id,
        ClientUpdate(),
    )

    assert unchanged.name == "Original Name"
    assert unchanged.email is None


async def test_update_client_rejects_foreign_client(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "update-real-owner@example.com",
    )

    another_owner = await create_test_user(
        db_session,
        "update-other-owner@example.com",
    )

    client = await create_client(
        db_session,
        owner.id,
        ClientCreate(name="Private Client"),
    )

    with pytest.raises(ClientNotFound):
        await update_client(
            db_session,
            client.id,
            another_owner.id,
            ClientUpdate(name="Hijacked"),
        )


async def test_delete_client_and_reject_missing_client(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "delete-owner@example.com",
    )

    client = await create_client(
        db_session,
        owner.id,
        ClientCreate(name="To Delete"),
    )

    await delete_client(
        db_session,
        client.id,
        owner.id,
    )

    with pytest.raises(ClientNotFound):
        await get_client(
            db_session,
            client.id,
            owner.id,
        )

    with pytest.raises(ClientNotFound):
        await delete_client(
            db_session,
            client.id,
            owner.id,
        )


async def test_delete_client_rejects_foreign_owner(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "delete-real-owner@example.com",
    )

    another_owner = await create_test_user(
        db_session,
        "delete-other-owner@example.com",
    )

    client = await create_client(
        db_session,
        owner.id,
        ClientCreate(name="Protected Client"),
    )

    with pytest.raises(ClientNotFound):
        await delete_client(
            db_session,
            client.id,
            another_owner.id,
        )


def test_client_schemas_validate_name() -> None:
    with pytest.raises(ValidationError):
        ClientCreate(name="   ")

    with pytest.raises(ValidationError):
        ClientUpdate(name=None)
