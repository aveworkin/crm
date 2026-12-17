from datetime import date
from decimal import Decimal

import pytest

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.schemas.client import ClientCreate
from app.schemas.deal import DealCreate, DealUpdate
from app.services.client import create_client
from app.services.deal import (
    create_deal,
    delete_deal,
    get_deal,
    list_deals,
    update_deal,
)
from app.services.exceptions import ClientNotFound, DealNotFound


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


async def create_test_client(
    session: AsyncSession,
    owner_id: int,
    name: str,
):
    return await create_client(
        session,
        owner_id,
        ClientCreate(name=name),
    )


async def test_create_and_get_deal(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "deal-owner@example.com",
    )

    client = await create_test_client(
        db_session,
        owner.id,
        "John Smith",
    )

    deal = await create_deal(
        db_session,
        owner.id,
        DealCreate(
            client_id=client.id,
            title="Website Development",
            amount=Decimal("1250.50"),
        ),
    )

    assert deal.id is not None
    assert deal.owner_id == owner.id
    assert deal.client_id == client.id
    assert deal.title == "Website Development"
    assert deal.amount == Decimal("1250.50")
    assert deal.currency == "EUR"
    assert deal.status == "new"
    assert deal.created_at is not None
    assert deal.updated_at is not None

    retrieved = await get_deal(
        db_session,
        deal.id,
        owner.id,
    )

    assert retrieved.id == deal.id
    assert isinstance(retrieved.amount, Decimal)


async def test_create_deal_rejects_foreign_or_missing_client(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "deal-first-owner@example.com",
    )
    owner_id = owner.id

    another_owner = await create_test_user(
        db_session,
        "deal-second-owner@example.com",
    )

    foreign_client = await create_test_client(
        db_session,
        another_owner.id,
        "Foreign Client",
    )

    with pytest.raises(ClientNotFound):
        await create_deal(
            db_session,
            owner.id,
            DealCreate(
                client_id=foreign_client.id,
                title="Invalid Deal",
                amount=Decimal("100.00"),
            ),
        )

    with pytest.raises(ClientNotFound):
        await create_deal(
            db_session,
            owner_id,
            DealCreate(
                client_id=999999,
                title="Missing Client Deal",
                amount=Decimal("100.00"),
            ),
        )


async def test_list_deals_filters_and_paginates(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "deal-list-owner@example.com",
    )

    another_owner = await create_test_user(
        db_session,
        "deal-list-other@example.com",
    )

    client_one = await create_test_client(
        db_session,
        owner.id,
        "Client One",
    )

    client_two = await create_test_client(
        db_session,
        owner.id,
        "Client Two",
    )

    foreign_client = await create_test_client(
        db_session,
        another_owner.id,
        "Foreign Client",
    )

    first = await create_deal(
        db_session,
        owner.id,
        DealCreate(
            client_id=client_one.id,
            title="Deal One",
            amount=Decimal("100.00"),
            status="new",
        ),
    )

    second = await create_deal(
        db_session,
        owner.id,
        DealCreate(
            client_id=client_one.id,
            title="Deal Two",
            amount=Decimal("200.00"),
            status="won",
        ),
    )

    third = await create_deal(
        db_session,
        owner.id,
        DealCreate(
            client_id=client_two.id,
            title="Deal Three",
            amount=Decimal("300.00"),
            status="new",
        ),
    )

    await create_deal(
        db_session,
        another_owner.id,
        DealCreate(
            client_id=foreign_client.id,
            title="Foreign Deal",
            amount=Decimal("500.00"),
        ),
    )

    all_deals = await list_deals(
        db_session,
        owner.id,
    )

    assert len(all_deals) == 3
    assert {deal.id for deal in all_deals} == {
        first.id,
        second.id,
        third.id,
    }

    new_deals = await list_deals(
        db_session,
        owner.id,
        status="new",
    )

    assert {deal.id for deal in new_deals} == {
        first.id,
        third.id,
    }

    client_deals = await list_deals(
        db_session,
        owner.id,
        client_id=client_one.id,
    )

    assert {deal.id for deal in client_deals} == {
        first.id,
        second.id,
    }

    filtered_deals = await list_deals(
        db_session,
        owner.id,
        client_id=client_one.id,
        status="won",
    )

    assert len(filtered_deals) == 1
    assert filtered_deals[0].id == second.id

    page = await list_deals(
        db_session,
        owner.id,
        limit=1,
        offset=1,
    )

    assert len(page) == 1
    assert page[0].id == all_deals[1].id


async def test_list_deals_rejects_foreign_client_filter(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "deal-filter-owner@example.com",
    )

    another_owner = await create_test_user(
        db_session,
        "deal-filter-other@example.com",
    )

    foreign_client = await create_test_client(
        db_session,
        another_owner.id,
        "Private Client",
    )

    with pytest.raises(ClientNotFound):
        await list_deals(
            db_session,
            owner.id,
            client_id=foreign_client.id,
        )


async def test_get_deal_rejects_missing_and_foreign_deals(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "deal-read-owner@example.com",
    )

    another_owner = await create_test_user(
        db_session,
        "deal-read-other@example.com",
    )

    client = await create_test_client(
        db_session,
        owner.id,
        "Client",
    )

    deal = await create_deal(
        db_session,
        owner.id,
        DealCreate(
            client_id=client.id,
            title="Private Deal",
            amount=Decimal("250.00"),
        ),
    )

    with pytest.raises(DealNotFound):
        await get_deal(
            db_session,
            deal.id,
            another_owner.id,
        )

    with pytest.raises(DealNotFound):
        await get_deal(
            db_session,
            999999,
            owner.id,
        )


async def test_update_deal_supports_partial_updates(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "deal-update-owner@example.com",
    )

    client = await create_test_client(
        db_session,
        owner.id,
        "Client",
    )

    deal = await create_deal(
        db_session,
        owner.id,
        DealCreate(
            client_id=client.id,
            title="Original Deal",
            amount=Decimal("1000.00"),
            expected_close_date=date(2027, 1, 15),
        ),
    )
    deal_id = deal.id
    owner_id = owner.id

    updated = await update_deal(
        db_session,
        deal.id,
        owner.id,
        DealUpdate(
            title="Updated Deal",
            amount=Decimal("1500.75"),
            status="in_progress",
            expected_close_date=None,
        ),
    )

    assert updated.title == "Updated Deal"
    assert updated.amount == Decimal("1500.75")
    assert updated.status == "in_progress"
    assert updated.expected_close_date is None

    unchanged = await update_deal(
        db_session,
        deal.id,
        owner.id,
        DealUpdate(),
    )

    assert unchanged.title == "Updated Deal"
    assert unchanged.amount == Decimal("1500.75")


async def test_update_deal_can_change_client_but_not_to_foreign_client(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "deal-change-owner@example.com",
    )

    another_owner = await create_test_user(
        db_session,
        "deal-change-other@example.com",
    )

    first_client = await create_test_client(
        db_session,
        owner.id,
        "First Client",
    )

    second_client = await create_test_client(
        db_session,
        owner.id,
        "Second Client",
    )
    second_client_id = second_client.id

    foreign_client = await create_test_client(
        db_session,
        another_owner.id,
        "Foreign Client",
    )

    deal = await create_deal(
        db_session,
        owner.id,
        DealCreate(
            client_id=first_client.id,
            title="Transferable Deal",
            amount=Decimal("700.00"),
        ),
    )

    deal_id = deal.id
    owner_id = owner.id

    updated = await update_deal(
        db_session,
        deal.id,
        owner.id,
        DealUpdate(client_id=second_client.id),
    )

    assert updated.client_id == second_client.id

    with pytest.raises(ClientNotFound):
        await update_deal(
            db_session,
            deal.id,
            owner.id,
            DealUpdate(client_id=foreign_client.id),
        )

    unchanged = await get_deal(
        db_session,
        deal_id,
        owner_id,
    )

    assert unchanged.client_id == second_client_id


async def test_update_deal_rejects_foreign_deal(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "deal-protected-owner@example.com",
    )

    another_owner = await create_test_user(
        db_session,
        "deal-protected-other@example.com",
    )

    client = await create_test_client(
        db_session,
        owner.id,
        "Client",
    )

    deal = await create_deal(
        db_session,
        owner.id,
        DealCreate(
            client_id=client.id,
            title="Protected Deal",
            amount=Decimal("300.00"),
        ),
    )

    with pytest.raises(DealNotFound):
        await update_deal(
            db_session,
            deal.id,
            another_owner.id,
            DealUpdate(title="Hijacked Deal"),
        )


async def test_delete_deal_and_reject_foreign_owner(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "deal-delete-owner@example.com",
    )

    another_owner = await create_test_user(
        db_session,
        "deal-delete-other@example.com",
    )

    client = await create_test_client(
        db_session,
        owner.id,
        "Client",
    )

    deal = await create_deal(
        db_session,
        owner.id,
        DealCreate(
            client_id=client.id,
            title="Deal to Delete",
            amount=Decimal("450.00"),
        ),
    )
    deal_id = deal.id
    owner_id = owner.id

    with pytest.raises(DealNotFound):
        await delete_deal(
            db_session,
            deal.id,
            another_owner.id,
        )

    await delete_deal(
        db_session,
        deal_id,
        owner_id,
    )

    with pytest.raises(DealNotFound):
        await get_deal(
            db_session,
            deal_id,
            owner_id,
        )

    with pytest.raises(DealNotFound):
        await delete_deal(
            db_session,
            deal_id,
            owner_id,
        )


def test_deal_schemas_validate_values() -> None:
    with pytest.raises(ValidationError):
        DealCreate(
            client_id=1,
            title="Negative Amount",
            amount=Decimal("-1.00"),
        )

    with pytest.raises(ValidationError):
        DealCreate(
            client_id=1,
            title="Invalid Precision",
            amount=Decimal("10.123"),
        )

    with pytest.raises(ValidationError):
        DealCreate(
            client_id=1,
            title="Invalid Currency",
            amount=Decimal("10.00"),
            currency="eu",
        )

    with pytest.raises(ValidationError):
        DealCreate(
            client_id=1,
            title="Invalid Status",
            amount=Decimal("10.00"),
            status="pending",
        )

    with pytest.raises(ValidationError):
        DealUpdate(amount=None)

    with pytest.raises(ValidationError):
        DealUpdate(status=None)
