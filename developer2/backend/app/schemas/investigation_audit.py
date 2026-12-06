"""API response schemas for Investigation Workspace and Decision Audit endpoints.

Reuses frozen contracts from `app/schemas/contracts.py` without duplicating
or altering canonical contract definitions.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.contracts import (
    AuditContract,
    EventContract,
    InvestigationContract,
    RelatedEntityType,
    SignalContract,
)


class InvestigationListResponse(BaseModel):
    """Standard paginated list envelope for canonical Investigation records."""

    model_config = ConfigDict(extra="forbid")

    items: list[InvestigationContract]
    total: int = Field(ge=0)
    source: str = "database"
    api_version: str = "v1"


class AuditListResponse(BaseModel):
    """Standard paginated list envelope for canonical Decision Audit records."""

    model_config = ConfigDict(extra="forbid")

    items: list[AuditContract]
    total: int = Field(ge=0)
    source: str = "database"
    api_version: str = "v1"


class EvidenceBundle(BaseModel):
    """Resolved contract-valid event and signal evidence items."""

    model_config = ConfigDict(extra="forbid")

    events: list[EventContract] = Field(default_factory=list)
    signals: list[SignalContract] = Field(default_factory=list)


class LinkedEntityWithProvenance(BaseModel):
    """Deduplicated entity derived strictly from resolved Event/Signal evidence."""

    model_config = ConfigDict(extra="forbid")

    entity_type: RelatedEntityType
    entity_id: str = Field(min_length=1)
    relationship: str = Field(min_length=1)
    provenance_ref_ids: list[str] = Field(default_factory=list)


class EvidenceAvailability(BaseModel):
    """Explicit availability and resolution status distinguishing missing vs unavailable."""

    model_config = ConfigDict(extra="forbid")

    events_available: bool
    signals_available: bool
    resolution_status: Literal["resolved", "partial", "not_found", "source_unavailable"]
    detail: str


class InvestigationDetailResponse(BaseModel):
    """Detail wrapper for Investigation Workspace UI without modifying InvestigationContract."""

    model_config = ConfigDict(extra="forbid")

    investigation: InvestigationContract
    evidence: EvidenceBundle
    linked_entities: list[LinkedEntityWithProvenance] = Field(default_factory=list)
    unresolved_refs: list[str] = Field(default_factory=list)
    evidence_source: str
    evidence_availability: EvidenceAvailability
    api_version: str = "v1"


class AuditDetailResponse(BaseModel):
    """Detail wrapper for Decision Audit UI without modifying AuditContract."""

    model_config = ConfigDict(extra="forbid")

    audit: AuditContract
    evidence: EvidenceBundle
    unresolved_event_ids: list[str] = Field(default_factory=list)
    unresolved_signal_ids: list[str] = Field(default_factory=list)
    evidence_source: str
    evidence_availability: EvidenceAvailability
    api_version: str = "v1"
