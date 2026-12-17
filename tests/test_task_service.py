from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client import Client
from app.models.deal import Deal
from app.models.task import Task
from app.models.user import User

from app.repositories.task import (
    get_pending_reminders,
    mark_reminder_sent,
)

from app.schemas.client import ClientCreate
from app.schemas.deal import DealCreate
from app.schemas.task import TaskCreate, TaskUpdate

from app.services.client import create_client
from app.services.deal import create_deal
from app.services.task import (
    create_task,
    delete_task,
    get_task,
    list_tasks,
    update_task,
)

from app.services.exceptions import (
    ClientNotFound,
    DealNotFound,
    TaskNotFound,
    TaskValidationError,
)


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
) -> Client:
    return await create_client(
        session,
        owner_id,
        ClientCreate(name=name),
    )


async def create_test_deal(
    session: AsyncSession,
    owner_id: int,
    client_id: int,
    title: str,
) -> Deal:
    return await create_deal(
        session,
        owner_id,
        DealCreate(
            client_id=client_id,
            title=title,
            amount=Decimal("100.00"),
        ),
    )


async def test_create_independent_and_deal_tasks(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "task-create-owner@example.com",
    )

    owner_id = owner.id

    independent = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            title="Prepare monthly report",
        ),
    )

    assert independent.id is not None
    assert independent.owner_id == owner_id
    assert independent.client_id is None
    assert independent.deal_id is None
    assert independent.status == "todo"
    assert independent.priority == "medium"

    client = await create_test_client(
        db_session,
        owner_id,
        "John Smith",
    )
    client_id = client.id

    deal = await create_test_deal(
        db_session,
        owner_id,
        client_id,
        "Website Development",
    )

    task = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            deal_id=deal.id,
            title="Discuss project requirements",
            priority="high",
        ),
    )

    assert task.deal_id == deal.id
    assert task.client_id == client_id

    completed = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            title="Already completed task",
            status="completed",
        ),
    )

    assert completed.completed_at is not None


async def test_create_task_rejects_foreign_and_inconsistent_links(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "task-first-owner@example.com",
    )
    owner_id = owner.id

    another_owner = await create_test_user(
        db_session,
        "task-second-owner@example.com",
    )
    another_owner_id = another_owner.id

    own_client = await create_test_client(
        db_session,
        owner_id,
        "Own Client",
    )
    own_client_id = own_client.id

    second_client = await create_test_client(
        db_session,
        owner_id,
        "Second Client",
    )
    second_client_id = second_client.id

    foreign_client = await create_test_client(
        db_session,
        another_owner_id,
        "Foreign Client",
    )
    foreign_client_id = foreign_client.id

    own_deal = await create_test_deal(
        db_session,
        owner_id,
        second_client_id,
        "Own Deal",
    )
    own_deal_id = own_deal.id

    foreign_deal = await create_test_deal(
        db_session,
        another_owner_id,
        foreign_client_id,
        "Foreign Deal",
    )
    foreign_deal_id = foreign_deal.id

    with pytest.raises(ClientNotFound):
        await create_task(
            db_session,
            owner_id,
            TaskCreate(
                client_id=foreign_client_id,
                title="Foreign Client Task",
            ),
        )

    with pytest.raises(DealNotFound):
        await create_task(
            db_session,
            owner_id,
            TaskCreate(
                deal_id=foreign_deal_id,
                title="Foreign Deal Task",
            ),
        )

    with pytest.raises(TaskValidationError):
        await create_task(
            db_session,
            owner_id,
            TaskCreate(
                client_id=own_client_id,
                deal_id=own_deal_id,
                title="Mismatched Task",
            ),
        )


async def test_list_tasks_filters_and_paginates(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "task-list-owner@example.com",
    )
    owner_id = owner.id

    another_owner = await create_test_user(
        db_session,
        "task-list-other@example.com",
    )
    another_owner_id = another_owner.id

    client_one = await create_test_client(
        db_session,
        owner_id,
        "Client One",
    )
    client_one_id = client_one.id

    client_two = await create_test_client(
        db_session,
        owner_id,
        "Client Two",
    )
    client_two_id = client_two.id

    deal_one = await create_test_deal(
        db_session,
        owner_id,
        client_one_id,
        "Deal One",
    )
    deal_one_id = deal_one.id

    deal_two = await create_test_deal(
        db_session,
        owner_id,
        client_two_id,
        "Deal Two",
    )
    deal_two_id = deal_two.id

    foreign_client = await create_test_client(
        db_session,
        another_owner_id,
        "Foreign Client",
    )

    first = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            client_id=client_one_id,
            deal_id=deal_one_id,
            title="Task One",
            priority="high",
            status="todo",
        ),
    )

    second = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            client_id=client_one_id,
            deal_id=deal_one_id,
            title="Task Two",
            priority="low",
            status="in_progress",
        ),
    )

    third = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            client_id=client_two_id,
            deal_id=deal_two_id,
            title="Task Three",
            priority="urgent",
            status="completed",
        ),
    )

    await create_task(
        db_session,
        another_owner_id,
        TaskCreate(
            client_id=foreign_client.id,
            title="Foreign Task",
        ),
    )

    all_tasks = await list_tasks(
        db_session,
        owner_id,
    )

    assert len(all_tasks) == 3
    assert {task.id for task in all_tasks} == {
        first.id,
        second.id,
        third.id,
    }

    client_tasks = await list_tasks(
        db_session,
        owner_id,
        client_id=client_one_id,
    )

    assert len(client_tasks) == 2

    deal_tasks = await list_tasks(
        db_session,
        owner_id,
        deal_id=deal_one_id,
    )

    assert len(deal_tasks) == 2

    todo_tasks = await list_tasks(
        db_session,
        owner_id,
        status="todo",
    )

    assert len(todo_tasks) == 1
    assert todo_tasks[0].id == first.id

    urgent_tasks = await list_tasks(
        db_session,
        owner_id,
        priority="urgent",
    )

    assert len(urgent_tasks) == 1
    assert urgent_tasks[0].id == third.id

    page = await list_tasks(
        db_session,
        owner_id,
        limit=1,
        offset=1,
    )

    assert len(page) == 1
    assert page[0].id == all_tasks[1].id


async def test_list_tasks_rejects_foreign_filters(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "task-filter-owner@example.com",
    )
    owner_id = owner.id

    another_owner = await create_test_user(
        db_session,
        "task-filter-other@example.com",
    )
    another_owner_id = another_owner.id

    foreign_client = await create_test_client(
        db_session,
        another_owner_id,
        "Foreign Client",
    )
    foreign_client_id = foreign_client.id

    foreign_deal = await create_test_deal(
        db_session,
        another_owner_id,
        foreign_client_id,
        "Foreign Deal",
    )
    foreign_deal_id = foreign_deal.id

    with pytest.raises(ClientNotFound):
        await list_tasks(
            db_session,
            owner_id,
            client_id=foreign_client_id,
        )

    with pytest.raises(DealNotFound):
        await list_tasks(
            db_session,
            owner_id,
            deal_id=foreign_deal_id,
        )


async def test_get_task_rejects_missing_and_foreign_tasks(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "task-read-owner@example.com",
    )
    owner_id = owner.id

    another_owner = await create_test_user(
        db_session,
        "task-read-other@example.com",
    )
    another_owner_id = another_owner.id

    task = await create_task(
        db_session,
        owner_id,
        TaskCreate(title="Private Task"),
    )
    task_id = task.id

    with pytest.raises(TaskNotFound):
        await get_task(
            db_session,
            task_id,
            another_owner_id,
        )

    with pytest.raises(TaskNotFound):
        await get_task(
            db_session,
            999999,
            owner_id,
        )


async def test_update_task_completion_and_reminder_reset(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "task-update-owner@example.com",
    )
    owner_id = owner.id

    now = datetime.now(timezone.utc)

    task = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            title="Important Task",
            due_at=now + timedelta(hours=3),
            reminder_at=now + timedelta(hours=2),
        ),
    )
    task_id = task.id

    # Имитируем уже отправленное напоминание.
    task.reminder_sent_at = now
    await db_session.commit()

    # Изменение срока не должно проходить,
    # если напоминание оказывается позже срока.
    with pytest.raises(TaskValidationError):
        await update_task(
            db_session,
            task_id,
            owner_id,
            TaskUpdate(
                due_at=now + timedelta(hours=1),
            ),
        )

    # Изменение времени напоминания сбрасывает отметку.
    updated = await update_task(
        db_session,
        task_id,
        owner_id,
        TaskUpdate(
            reminder_at=now + timedelta(minutes=30),
        ),
    )

    assert updated.reminder_sent_at is None

    # Завершение задачи автоматически заполняет completed_at.
    completed = await update_task(
        db_session,
        task_id,
        owner_id,
        TaskUpdate(status="completed"),
    )

    assert completed.completed_at is not None

    # Повторное открытие очищает completed_at.
    reopened = await update_task(
        db_session,
        task_id,
        owner_id,
        TaskUpdate(status="in_progress"),
    )

    assert reopened.completed_at is None


async def test_update_task_changes_deal_and_client_consistently(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "task-change-owner@example.com",
    )
    owner_id = owner.id

    another_owner = await create_test_user(
        db_session,
        "task-change-other@example.com",
    )
    another_owner_id = another_owner.id

    first_client = await create_test_client(
        db_session,
        owner_id,
        "First Client",
    )
    first_client_id = first_client.id

    second_client = await create_test_client(
        db_session,
        owner_id,
        "Second Client",
    )
    second_client_id = second_client.id

    deal_one = await create_test_deal(
        db_session,
        owner_id,
        first_client_id,
        "First Deal",
    )

    deal_two = await create_test_deal(
        db_session,
        owner_id,
        second_client_id,
        "Second Deal",
    )
    deal_two_id = deal_two.id

    foreign_client = await create_test_client(
        db_session,
        another_owner_id,
        "Foreign Client",
    )
    foreign_client_id = foreign_client.id

    task = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            deal_id=deal_one.id,
            title="Transferable Task",
        ),
    )
    task_id = task.id

    # При смене сделки клиент меняется автоматически.
    updated = await update_task(
        db_session,
        task_id,
        owner_id,
        TaskUpdate(deal_id=deal_two_id),
    )

    assert updated.deal_id == deal_two_id
    assert updated.client_id == second_client_id

    # Нельзя связать сделку с чужим клиентом.
    with pytest.raises(ClientNotFound):
        await update_task(
            db_session,
            task_id,
            owner_id,
            TaskUpdate(client_id=foreign_client_id),
        )

    # Проверяем, что неудачное изменение откатилось.
    unchanged = await get_task(
        db_session,
        task_id,
        owner_id,
    )

    assert unchanged.client_id == second_client_id
    assert unchanged.deal_id == deal_two_id


async def test_update_task_rejects_clearing_client_with_deal(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "task-clear-owner@example.com",
    )
    owner_id = owner.id

    client = await create_test_client(
        db_session,
        owner_id,
        "Client",
    )

    deal = await create_test_deal(
        db_session,
        owner_id,
        client.id,
        "Deal",
    )

    task = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            deal_id=deal.id,
            title="Linked Task",
        ),
    )
    task_id = task.id

    with pytest.raises(TaskValidationError):
        await update_task(
            db_session,
            task_id,
            owner_id,
            TaskUpdate(client_id=None),
        )

    # Сначала можно очистить сделку, затем клиента.
    updated = await update_task(
        db_session,
        task_id,
        owner_id,
        TaskUpdate(deal_id=None),
    )

    assert updated.deal_id is None
    assert updated.client_id == client.id

    updated = await update_task(
        db_session,
        task_id,
        owner_id,
        TaskUpdate(client_id=None),
    )

    assert updated.client_id is None


async def test_delete_task_and_reject_foreign_owner(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "task-delete-owner@example.com",
    )
    owner_id = owner.id

    another_owner = await create_test_user(
        db_session,
        "task-delete-other@example.com",
    )
    another_owner_id = another_owner.id

    task = await create_task(
        db_session,
        owner_id,
        TaskCreate(title="Task to Delete"),
    )
    task_id = task.id

    with pytest.raises(TaskNotFound):
        await delete_task(
            db_session,
            task_id,
            another_owner_id,
        )

    await delete_task(
        db_session,
        task_id,
        owner_id,
    )

    with pytest.raises(TaskNotFound):
        await get_task(
            db_session,
            task_id,
            owner_id,
        )

    with pytest.raises(TaskNotFound):
        await delete_task(
            db_session,
            task_id,
            owner_id,
        )


async def test_pending_reminders_and_mark_as_sent(
    db_session: AsyncSession,
) -> None:
    owner = await create_test_user(
        db_session,
        "task-reminder-owner@example.com",
    )
    owner_id = owner.id

    now = datetime.now(timezone.utc)

    todo_task = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            title="Pending Todo",
            due_at=now + timedelta(hours=2),
            reminder_at=now - timedelta(minutes=5),
        ),
    )
    todo_id = todo_task.id

    progress_task = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            title="Pending In Progress",
            status="in_progress",
            due_at=now + timedelta(hours=2),
            reminder_at=now - timedelta(minutes=3),
        ),
    )
    progress_id = progress_task.id

    completed_task = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            title="Completed Task",
            status="completed",
            due_at=now + timedelta(hours=2),
            reminder_at=now - timedelta(minutes=2),
        ),
    )

    cancelled_task = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            title="Cancelled Task",
            status="cancelled",
            due_at=now + timedelta(hours=2),
            reminder_at=now - timedelta(minutes=1),
        ),
    )

    future_task = await create_task(
        db_session,
        owner_id,
        TaskCreate(
            title="Future Reminder",
            due_at=now + timedelta(hours=3),
            reminder_at=now + timedelta(hours=1),
        ),
    )

    # Уже отправленное напоминание не должно повторяться.
    todo_task.reminder_sent_at = now
    await db_session.commit()

    pending = await get_pending_reminders(
        db_session,
        now,
    )

    pending_ids = {task.id for task in pending}

    assert pending_ids == {progress_id}

    # Снимаем отметку с первого сообщения и проверяем,
    # что оно больше не выбирается.
    pending_task = pending[0]

    await mark_reminder_sent(
        db_session,
        pending_task,
        now,
    )

    await db_session.commit()

    pending_again = await get_pending_reminders(
        db_session,
        now,
    )

    assert pending_again == []

    # Future, completed и cancelled не попали в очередь.
    assert completed_task.id not in pending_ids
    assert cancelled_task.id not in pending_ids
    assert future_task.id not in pending_ids
    assert todo_id not in pending_ids


def test_task_schemas_validate_values() -> None:
    with pytest.raises(ValidationError):
        TaskCreate(title="   ")

    with pytest.raises(ValidationError):
        TaskCreate(
            title="Invalid Status",
            status="pending",
        )

    with pytest.raises(ValidationError):
        TaskCreate(
            title="Invalid Priority",
            priority="critical",
        )

    with pytest.raises(ValidationError):
        TaskCreate(
            title="Naive Date",
            due_at=datetime(2027, 1, 15, 15, 0),
        )

    with pytest.raises(ValidationError):
        TaskCreate(
            title="Invalid Reminder",
            due_at=datetime(
                2027, 1, 15, 14, 0,
                tzinfo=timezone.utc,
            ),
            reminder_at=datetime(
                2027, 1, 15, 15, 0,
                tzinfo=timezone.utc,
            ),
        )

    with pytest.raises(ValidationError):
        TaskUpdate(status=None)

    with pytest.raises(ValidationError):
        TaskUpdate(priority=None)
