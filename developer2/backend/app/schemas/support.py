"""Request and response schemas for Support Agent API endpoints.

Kept strictly separate from frozen Phase 1 contracts (`app/schemas/contracts.py`).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.contracts import EventContract, SignalContract


class SupportAnalysisContextPayload(BaseModel):
    """Optional support/recovery context payload supplied alongside an EventContract."""

    model_config = ConfigDict(extra="forbid")

    recent_support_events: list[EventContract] = Field(default_factory=list)
    recent_mfa_events: list[EventContract] = Field(default_factory=list)
    established_support_channels: list[str] | None = None
    known_device_ids: list[str] | None = None
    known_ip_addresses: list[str] | None = None
    recent_mfa_count: int | None = Field(default=None, ge=0)


class SupportAnalyzeRequest(BaseModel):
    """Request body for `POST /api/v1/agents/support/analyze`."""

    model_config = ConfigDict(extra="forbid")

    event: EventContract
    context: SupportAnalysisContextPayload | None = None


class SupportAnalyzeResponse(BaseModel):
    """Response body for `POST /api/v1/agents/support/analyze`."""

    event_id: str
    signals: list[SignalContract]
    signal_count: int = Field(ge=0)
    triggered_rules: list[str]
    api_version: str = "v1"
