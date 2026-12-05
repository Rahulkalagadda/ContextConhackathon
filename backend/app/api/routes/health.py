"""Health check endpoint for SentinelX backend."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import check_db_connection, get_db
from app.memory import inspect_memory_provider_health
from app.schemas.responses import DatabaseHealth, HealthResponse, MekoHealth

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Backend health check",
    description="Verifies FastAPI responsiveness, SQLite connectivity, and Phase 1 status.",
)
def get_health(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    db_ok = False
    try:
        db_ok = check_db_connection(db)
    except Exception:
        db_ok = False

    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    meko_status = (
        "configured"
        if settings.meko_enabled and settings.meko_base_url
        else "disabled_phase1"
    )

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=f"{settings.app_name} Backend",
        version=settings.app_version,
        environment=settings.app_env,
        database=DatabaseHealth(
            status="connected" if db_ok else "error",
            driver="sqlite",
        ),
        meko_integration=MekoHealth(
            enabled=settings.meko_enabled,
            required=False,
            status=meko_status,
        ),
        memory_provider=inspect_memory_provider_health(settings=settings, session=db),
        timestamp=datetime.now(UTC),
    )
