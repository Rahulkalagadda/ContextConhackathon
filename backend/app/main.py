"""SentinelX FastAPI backend application entrypoint."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import health_router, intelligence_router, v1_router
from app.core.config import Settings, get_settings
from app.core.database import get_session_factory, init_db
from app.core.logging import configure_logging, get_logger
from app.memory import MekoConfigurationError
from app.schemas.responses import ErrorResponse
from app.services.seed import seed_database


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)
    logger = get_logger("app.main")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        init_db()
        if settings.auto_seed_fixtures:
            session_factory = get_session_factory()
            with session_factory() as session:
                seed_database(session, settings.fixtures_dir, only_if_empty=True)
        logger.info(
            "SentinelX backend started",
            extra={
                "app_env": settings.app_env,
                "port": settings.backend_port,
                "meko_enabled": settings.meko_enabled,
            },
        )
        yield
        logger.info("SentinelX backend shutting down")

    application = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        description=(
            "SentinelX Phase 1 Foundation Backend — exposes health status, frozen "
            "shared contracts, and locally seeded SQLite fixtures."
        ),
        lifespan=lifespan,
    )

    if settings_override is not None:
        application.dependency_overrides[get_settings] = lambda: settings_override

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        started = time.perf_counter()

        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        response.headers["X-Request-ID"] = request_id

        logger.info(
            "HTTP request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    def _error_response(
        request: Request,
        status_code: int,
        error_code: str,
        detail: str,
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        payload = ErrorResponse(
            detail=detail,
            error_code=error_code,
            request_id=request_id,
            timestamp=datetime.now(UTC),
        )
        return JSONResponse(status_code=status_code, content=payload.model_dump(mode="json"))

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return _error_response(
            request=request,
            status_code=exc.status_code,
            error_code="http_error",
            detail=str(exc.detail),
        )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _error_response(
            request=request,
            status_code=422,
            error_code="validation_error",
            detail=f"Request validation failed: {exc.errors()}",
        )

    @application.exception_handler(MekoConfigurationError)
    async def meko_config_exception_handler(
        request: Request, exc: MekoConfigurationError
    ) -> JSONResponse:
        return _error_response(
            request=request,
            status_code=503,
            error_code="memory_provider_unavailable",
            detail=str(exc),
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled backend exception",
            extra={"request_id": getattr(request.state, "request_id", None)},
        )
        return _error_response(
            request=request,
            status_code=500,
            error_code="internal_server_error",
            detail="An unexpected internal error occurred.",
        )

    application.include_router(health_router)
    application.include_router(v1_router, prefix=settings.api_v1_prefix)
    application.include_router(intelligence_router, prefix=settings.api_v1_prefix)

    return application


app = create_app()


if __name__ == "__main__":
    active_settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=active_settings.backend_host,
        port=active_settings.backend_port,
        reload=active_settings.app_env == "development",
    )
