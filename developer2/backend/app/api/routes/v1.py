"""Versioned /api/v1 foundation endpoints for TrailGuard Developer 2."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.responses import ApiVersionInfo
from app.schemas.schema_validator import CONTRACT_SCHEMA_FILES

router = APIRouter(tags=["v1-foundation"])


@router.get(
    "/info",
    response_model=ApiVersionInfo,
    summary="Developer 2 API v1 foundation metadata",
)
def get_v1_info(settings: Settings = Depends(get_settings)) -> ApiVersionInfo:
    return ApiVersionInfo(
        service=f"{settings.app_name} Backend",
        workstream="developer2",
        api_version="v1",
        contracts=list(CONTRACT_SCHEMA_FILES.keys()),
        status="foundation_ready",
    )
