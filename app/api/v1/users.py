from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.models.user import User
from app.schemas.user import UserCreate, UserRead
from app.services.user import register_user


router = APIRouter(
    prefix="/users",
    tags=["users"]
)


@router.post(
    "/",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED
)
async def create_user(
    user_data: UserCreate,
    session: AsyncSession = Depends(get_session)
) -> User:
    return await register_user(session, user_data)
