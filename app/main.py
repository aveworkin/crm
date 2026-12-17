from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.auth import router as auth_router
from app.api.v1.clients import router as clients_router
from app.api.v1.deals import router as deals_router
from app.api.v1.tasks import router as tasks_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.users import router as users_router
from app.core.config import settings
from app.web.routes import router as web_router
from app.services.exceptions import (
    ClientNotFound,
    DealNotFound,
    InvalidCredentials,
    InvalidRefreshToken,
    NotificationNotFound,
    TaskNotFound,
    TaskValidationError,
    UserAlreadyExists,
)


app = FastAPI(title="CRM")

app.add_middleware(
    SessionMiddleware,
    secret_key=f"{settings.csrf_secret_key}:crm-web-session:v1",
    session_cookie="crm_web_session",
    max_age=28800,
    same_site="lax",
    https_only=settings.refresh_cookie_secure,
)

app.mount(
    "/static",
    StaticFiles(directory="app/static"),
    name="static",
)


@app.exception_handler(UserAlreadyExists)
async def handle_user_already_exists(
    request: Request,
    exc: UserAlreadyExists
) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={"detail": str(exc)}
    )


@app.exception_handler(InvalidCredentials)
async def handle_invalid_credentials(
    request: Request,
    exc: InvalidCredentials
) -> JSONResponse:
    return JSONResponse(
        status_code=401,
        content={"detail": str(exc)},
        headers={"WWW-Authenticate": "Bearer"}
    )


@app.exception_handler(InvalidRefreshToken)
async def handle_invalid_refresh_token(
    request: Request,
    exc: InvalidRefreshToken
) -> JSONResponse:
    return JSONResponse(
        status_code=401,
        content={"detail": str(exc)}
    )


@app.exception_handler(ClientNotFound)
async def handle_client_not_found(
    request: Request,
    exc: ClientNotFound
) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"detail": "Client not found"}
    )


@app.exception_handler(DealNotFound)
async def handle_deal_not_found(
    request: Request,
    exc: DealNotFound
) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"detail": "Deal not found"}
    )


@app.exception_handler(TaskNotFound)
async def handle_task_not_found(
    request: Request,
    exc: TaskNotFound
) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"detail": "Task not found"}
    )


@app.exception_handler(TaskValidationError)
async def handle_task_validation_error(
    request: Request,
    exc: TaskValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": str(exc)}
    )


@app.exception_handler(NotificationNotFound)
async def handle_notification_not_found(
    request: Request,
    exc: NotificationNotFound,
) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"detail": "Notification not found"},
    )


app.include_router(users_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(clients_router, prefix="/api/v1")
app.include_router(deals_router, prefix="/api/v1")
app.include_router(tasks_router, prefix="/api/v1")
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(web_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
