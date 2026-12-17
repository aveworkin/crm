from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    Header,
    HTTPException,
    Response,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.csrf import create_csrf_token, verify_csrf_token
from app.core.db import get_session
from app.core.dependencies import get_current_user
from app.core.tokens import create_access_token
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserRead
from app.services.auth import authenticate_user
from app.services.exceptions import InvalidRefreshToken
from app.services.refresh_token import (
    issue_refresh_token,
    rotate_refresh_token,
    revoke_refresh_token,
)


router = APIRouter(
    prefix="/auth",
    tags=["auth"]
)


def validate_csrf(
    refresh_token: str | None,
    csrf_cookie: str | None,
    csrf_header: str | None,
) -> None:
    if not verify_csrf_token(
        refresh_token,
        csrf_cookie,
        csrf_header
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed"
        )


def set_auth_cookies(
    response: Response,
    refresh_token: str
) -> None:
    max_age = settings.refresh_token_expire_days * 86400

    csrf_token = create_csrf_token(refresh_token)

    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="lax",
        path="/api/v1/auth"
    )

    response.set_cookie(
        key="csrf_token",
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.refresh_cookie_secure,
        samesite="lax",
        path="/api/v1/auth"
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(
        key="refresh_token",
        path="/api/v1/auth",
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="lax"
    )

    response.delete_cookie(
        key="csrf_token",
        path="/api/v1/auth",
        httponly=False,
        secure=settings.refresh_cookie_secure,
        samesite="lax"
    )


@router.post(
    "/login",
    response_model=TokenResponse
)
async def login(
    credentials: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_session)
) -> TokenResponse:

    user = await authenticate_user(
        session,
        email=str(credentials.email),
        password=credentials.password
    )

    access_token = create_access_token(str(user.id))

    refresh_token = await issue_refresh_token(
        session,
        user_id=user.id
    )

    set_auth_cookies(response, refresh_token)

    return TokenResponse(
        access_token=access_token
    )


@router.post(
    "/refresh",
    response_model=TokenResponse
)
async def refresh_access_token(
    response: Response,
    refresh_token: str | None = Cookie(
        default=None,
        alias="refresh_token"
    ),
    csrf_cookie: str | None = Cookie(
        default=None,
        alias="csrf_token"
    ),
    csrf_header: str | None = Header(
        default=None,
        alias="X-CSRF-Token"
    ),
    session: AsyncSession = Depends(get_session)
) -> TokenResponse:

    if refresh_token is None:
        raise InvalidRefreshToken("Refresh token is missing")

    validate_csrf(
        refresh_token,
        csrf_cookie,
        csrf_header
    )

    new_refresh_token, user_id = await rotate_refresh_token(
        session,
        refresh_token
    )

    access_token = create_access_token(str(user_id))

    set_auth_cookies(response, new_refresh_token)

    return TokenResponse(
        access_token=access_token
    )


@router.get(
    "/me",
    response_model=UserRead
)
async def read_current_user(
    current_user: User = Depends(get_current_user)
) -> User:
    return current_user


@router.post(
    "/logout",
    status_code=204,
    response_class=Response
)
async def logout(
    refresh_token: str | None = Cookie(
        default=None,
        alias="refresh_token"
    ),
    csrf_cookie: str | None = Cookie(
        default=None,
        alias="csrf_token"
    ),
    csrf_header: str | None = Header(
        default=None,
        alias="X-CSRF-Token"
    ),
    session: AsyncSession = Depends(get_session)
) -> Response:

    if refresh_token is not None:
        validate_csrf(
            refresh_token,
            csrf_cookie,
            csrf_header
        )

        await revoke_refresh_token(
            session,
            refresh_token
        )

    response = Response(status_code=204)

    clear_auth_cookies(response)

    return response
