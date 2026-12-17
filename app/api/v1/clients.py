from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.dependencies import get_current_user
from app.models.client import Client
from app.models.user import User
from app.schemas.client import ClientCreate, ClientRead, ClientUpdate
from app.services.client import (
    create_client as create_client_service,
    delete_client as delete_client_service,
    get_client as get_client_service,
    list_clients as list_clients_service,
    update_client as update_client_service,
)


router = APIRouter(
    prefix="/clients",
    tags=["clients"],
)


@router.post(
    "/",
    response_model=ClientRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_client_endpoint(
    client_data: ClientCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Client:
    return await create_client_service(
        session,
        current_user.id,
        client_data,
    )


@router.get(
    "/",
    response_model=list[ClientRead],
)
async def read_clients(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[Client]:
    return await list_clients_service(
        session,
        current_user.id,
        limit,
        offset,
    )


@router.get(
    "/{client_id}",
    response_model=ClientRead,
)
async def read_client(
    client_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Client:
    return await get_client_service(
        session,
        client_id,
        current_user.id,
    )


@router.patch(
    "/{client_id}",
    response_model=ClientRead,
)
async def edit_client(
    client_id: int,
    client_data: ClientUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Client:
    return await update_client_service(
        session,
        client_id,
        current_user.id,
        client_data,
    )


@router.delete(
    "/{client_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def remove_client(
    client_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    await delete_client_service(
        session,
        client_id,
        current_user.id,
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
