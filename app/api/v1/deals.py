from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.dependencies import get_current_user
from app.models.deal import Deal
from app.models.user import User
from app.schemas.deal import (
    DealCreate,
    DealRead,
    DealStatus,
    DealUpdate,
)
from app.services.deal import (
    create_deal as create_deal_service,
    delete_deal as delete_deal_service,
    get_deal as get_deal_service,
    list_deals as list_deals_service,
    update_deal as update_deal_service,
)


router = APIRouter(
    prefix="/deals",
    tags=["deals"],
)


@router.post(
    "/",
    response_model=DealRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_deal_endpoint(
    deal_data: DealCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Deal:
    return await create_deal_service(
        session,
        current_user.id,
        deal_data,
    )


@router.get(
    "/",
    response_model=list[DealRead],
)
async def read_deals(
    client_id: int | None = Query(default=None, gt=0),
    deal_status: DealStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[Deal]:
    return await list_deals_service(
        session,
        current_user.id,
        client_id,
        deal_status,
        limit,
        offset,
    )


@router.get(
    "/{deal_id}",
    response_model=DealRead,
)
async def read_deal(
    deal_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Deal:
    return await get_deal_service(
        session,
        deal_id,
        current_user.id,
    )


@router.patch(
    "/{deal_id}",
    response_model=DealRead,
)
async def edit_deal(
    deal_id: int,
    deal_data: DealUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Deal:
    return await update_deal_service(
        session,
        deal_id,
        current_user.id,
        deal_data,
    )


@router.delete(
    "/{deal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def remove_deal(
    deal_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    await delete_deal_service(
        session,
        deal_id,
        current_user.id,
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
