from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import hashlib
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import settings
from app.core.database import close_database_connection
from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
    DraftValidationError,
)
from app.core.redis import close_redis_connection

logger = logging.getLogger("supportops.auth_diagnostics")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield

    await close_redis_connection()
    await close_database_connection()


def create_application() -> FastAPI:
    application = FastAPI(
        title=settings.app_name,
        description=settings.app_description,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def auth_diagnostics(
        request: Request,
        call_next,
    ):
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        authorization = request.headers.get("authorization", "")
        token_fingerprint = None
        if authorization.lower().startswith("bearer "):
            token = authorization.split(" ", 1)[1].strip()
            token_fingerprint = hashlib.sha256(
                token.encode("utf-8"),
            ).hexdigest()[:12]

        response = await call_next(request)
        response.headers["x-request-id"] = request_id

        if (
            settings.auth_diagnostics_enabled
            and settings.environment in {"development", "test"}
            and token_fingerprint
        ):
            user = getattr(request.state, "authenticated_user", None)
            logger.info(
                "authenticated_request",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "user_id": str(getattr(user, "id", "")) if user else None,
                    "user_email": getattr(user, "email", None),
                    "user_role": getattr(getattr(user, "role", None), "value", None),
                    "token_fingerprint": token_fingerprint,
                },
            )

        return response

    @application.exception_handler(ResourceNotFoundError)
    async def handle_not_found(
        _: Request,
        exc: ResourceNotFoundError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"detail": str(exc)},
        )

    @application.exception_handler(ResourceConflictError)
    async def handle_conflict(
        _: Request,
        exc: ResourceConflictError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc)},
        )

    @application.exception_handler(BusinessRuleError)
    async def handle_business_rule(
        _: Request,
        exc: BusinessRuleError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": str(exc)},
        )

    @application.exception_handler(DraftValidationError)
    async def handle_draft_validation(
        _: Request,
        exc: DraftValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "code": "draft_validation_failed",
                "message": str(exc),
                "errors": exc.errors,
            },
        )

    application.include_router(api_router)
    return application


app = create_application()
