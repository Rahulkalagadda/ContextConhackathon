"""API envelope and response schemas for SentinelX backend endpoints."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.contracts import (
    AuditContract,
    BenchmarkContract,
    EventContract,
    InvestigationContract,
    SignalContract,
    UTCDatetime,
)
from app.schemas.intelligence import MemoryProviderHealth


class DatabaseHealth(BaseModel):
    status: Literal["connected", "error"]
    driver: str


class MekoHealth(BaseModel):
    enabled: bool
    required: bool
    status: Literal["disabled_phase1", "configured"]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    database: DatabaseHealth
    meko_integration: MekoHealth
    memory_provider: MemoryProviderHealth | None = None
    timestamp: UTCDatetime


class ContractListResponse[ItemT](BaseModel):
    items: list[ItemT]
    total: int = Field(ge=0)
    source: str
    api_version: str = "v1"


EventListResponse = ContractListResponse[EventContract]
SignalListResponse = ContractListResponse[SignalContract]
InvestigationListResponse = ContractListResponse[InvestigationContract]
AuditListResponse = ContractListResponse[AuditContract]
BenchmarkListResponse = ContractListResponse[BenchmarkContract]


class MemoryCategoryFixtureResponse(BaseModel):
    categories: dict[str, list[dict[str, Any]]]
    source: str
    meko_connected: bool
    notice: str


class ErrorResponse(BaseModel):
    detail: str
    error_code: str
    request_id: str | None = None
    timestamp: UTCDatetime
