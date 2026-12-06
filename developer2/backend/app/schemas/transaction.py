"""Request and response schemas for Transaction Agent API endpoints.

Kept strictly separate from frozen Phase 1 contracts (`app/schemas/contracts.py`).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.contracts import EventContract, SignalContract


class TransactionAnalysisContextPayload(BaseModel):
    """Optional historical/context payload supplied alongside an EventContract."""

    model_config = ConfigDict(extra="forbid")

    baseline_avg_amount: float | str | None = None
    known_beneficiaries: list[str] | None = None
    recent_transactions: list[EventContract] = Field(default_factory=list)
    recent_events: list[EventContract] = Field(default_factory=list)
    prior_suspicious_signals: list[SignalContract] = Field(default_factory=list)


class TransactionAnalyzeRequest(BaseModel):
    """Request body for `POST /api/v1/agents/transaction/analyze`."""

    model_config = ConfigDict(extra="forbid")

    event: EventContract
    context: TransactionAnalysisContextPayload | None = None


class TransactionAnalyzeResponse(BaseModel):
    """Response body for `POST /api/v1/agents/transaction/analyze`."""

    event_id: str
    signals: list[SignalContract]
    signal_count: int = Field(ge=0)
    triggered_rules: list[str]
    api_version: str = "v1"
