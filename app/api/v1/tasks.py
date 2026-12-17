from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.dependencies import get_current_user
from app.models.task import Task
from app.models.user import User
from app.schemas.task import (
    TaskCreate,
    TaskPriority,
    TaskRead,
    TaskStatus,
    TaskUpdate,
)
from app.services.task import (
    create_task as create_task_service,
    delete_task as delete_task_service,
    get_task as get_task_service,
    list_tasks as list_tasks_service,
    update_task as update_task_service,
)


router = APIRouter(
    prefix="/tasks",
    tags=["tasks"],
)


@router.post(
    "/",
    response_model=TaskRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_task_endpoint(
    task_data: TaskCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Task:
    return await create_task_service(
        session,
        current_user.id,
        task_data,
    )


@router.get(
    "/",
    response_model=list[TaskRead],
)
async def read_tasks(
    client_id: int | None = Query(default=None, gt=0),
    deal_id: int | None = Query(default=None, gt=0),
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    task_priority: TaskPriority | None = Query(default=None, alias="priority"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[Task]:
    return await list_tasks_service(
        session,
        current_user.id,
        client_id,
        deal_id,
        task_status,
        task_priority,
        limit,
        offset,
    )


@router.get(
    "/{task_id}",
    response_model=TaskRead,
)
async def read_task(
    task_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Task:
    return await get_task_service(
        session,
        task_id,
        current_user.id,
    )


@router.patch(
    "/{task_id}",
    response_model=TaskRead,
)
async def edit_task(
    task_id: int,
    task_data: TaskUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Task:
    return await update_task_service(
        session,
        task_id,
        current_user.id,
        task_data,
    )


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def remove_task(
    task_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    await delete_task_service(
        session,
        task_id,
        current_user.id,
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
