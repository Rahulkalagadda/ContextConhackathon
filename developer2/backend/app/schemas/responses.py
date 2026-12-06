"""API envelope and response schemas for TrailGuard Developer 2 endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.schemas.contracts import UTCDatetime


class DatabaseHealth(BaseModel):
    status: Literal["connected", "error"]
    driver: str
    database_path: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    workstream: Literal["developer2"]
    version: str
    environment: str
    port: int
    database: DatabaseHealth
    contracts_loaded: list[str]
    timestamp: UTCDatetime


class ApiVersionInfo(BaseModel):
    service: str
    workstream: Literal["developer2"]
    api_version: str
    contracts: list[str]
    status: str


class ErrorResponse(BaseModel):
    detail: str
    error_code: str
    request_id: str | None = None
    timestamp: UTCDatetime
