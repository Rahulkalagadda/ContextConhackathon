"""Health check endpoint for TrailGuard Developer 2 backend."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import check_db_connection, get_db
from app.schemas.responses import DatabaseHealth, HealthResponse
from app.schemas.schema_validator import CONTRACT_SCHEMA_FILES, load_contract_schema

router = APIRouter(tags=["health"])


def _extract_sqlite_path(database_url: str) -> str:
    prefix = "sqlite:///"
    if database_url.startswith(prefix):
        raw_path = database_url[len(prefix) :]
        if raw_path == ":memory:":
            return ":memory:"
        return Path(raw_path).name
    return "configured"


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Developer 2 backend health check",
    description=(
        "Verifies FastAPI responsiveness, isolated SQLite connectivity, "
        "and availability of canonical shared contract schemas."
    ),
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

    loaded_contracts: list[str] = []
    contracts_ok = True
    for contract_name in CONTRACT_SCHEMA_FILES:
        try:
            load_contract_schema(contract_name, contracts_dir=settings.contracts_dir)
            loaded_contracts.append(contract_name)
        except Exception:
            contracts_ok = False

    overall_ok = db_ok and contracts_ok
    if not overall_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if overall_ok else "degraded",
        service=f"{settings.app_name} Backend",
        workstream="developer2",
        version=settings.app_version,
        environment=settings.app_env,
        port=settings.backend_port,
        database=DatabaseHealth(
            status="connected" if db_ok else "error",
            driver="sqlite",
            database_path=_extract_sqlite_path(settings.database_url),
        ),
        contracts_loaded=loaded_contracts,
        timestamp=datetime.now(UTC),
    )
