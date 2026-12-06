"""Grounded internal memory models and retrieval audit schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.contracts import (
    AgentId,
    MemoryNamespace,
    RecommendedAction,
    RelatedEntity,
    SignalEvidence,
    SignalSeverity,
    UTCDatetime,
)

_FORBIDDEN_MEMORY_KEYS = frozenset(
    {
        "is_fraud",
        "is_attack",
        "attack_type",
        "attack_family",
        "malicious_event_ids",
        "expected_outcome",
        "ground_truth",
        "campaign_role",
    }
)


class MemoryRecord(BaseModel):
    """Grounded internal memory record preserving source signal provenance."""

    model_config = ConfigDict(extra="forbid")

    memory_id: str = Field(min_length=1)
    namespace: MemoryNamespace
    account_id: str = Field(min_length=1)
    source_agent_id: AgentId
    source_event_id: str = Field(min_length=1)
    source_signal_id: str = Field(min_length=1)
    signal_type: str = Field(min_length=1)
    severity: SignalSeverity
    confidence: float = Field(ge=0.0, le=1.0)
    observed_at: UTCDatetime
    recommended_action: RecommendedAction
    summary: str = Field(min_length=1)
    evidence: list[SignalEvidence] = Field(default_factory=list)
    related_entities: list[RelatedEntity] = Field(default_factory=list)
    searchable_attributes: dict[str, str] = Field(default_factory=dict)

    @field_validator("searchable_attributes")
    @classmethod
    def reject_ground_truth_attributes(cls, value: dict[str, str]) -> dict[str, str]:
        for key in value:
            if key in _FORBIDDEN_MEMORY_KEYS:
                raise ValueError(f"Ground-truth key '{key}' is forbidden in MemoryRecord.")
        return value

    @field_validator("evidence")
    @classmethod
    def reject_ground_truth_evidence(cls, value: list[SignalEvidence]) -> list[SignalEvidence]:
        for item in value:
            if item.key in _FORBIDDEN_MEMORY_KEYS:
                raise ValueError(f"Ground-truth evidence key '{item.key}' is forbidden.")
        return value


class MemoryQuery(BaseModel):
    """Grounded exact-match retrieval query built from an inbound EventContract."""

    model_config = ConfigDict(extra="forbid")

    account_id: str = Field(min_length=1)
    event_id: str = Field(min_length=1)
    observed_at: UTCDatetime
    device_id: str | None = None
    ip_address: str | None = None
    searchable_attributes: dict[str, str] = Field(default_factory=dict)
    allowed_namespaces: tuple[MemoryNamespace, ...] = (
        MemoryNamespace.RAW_SIGNALS,
        MemoryNamespace.CONFIRMED_PATTERNS,
    )
    max_results: int = Field(default=10, ge=1, le=50)


class MemoryRetrievalOutcome(BaseModel):
    """Auditability payload describing what memory retrieval returned for one event."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool
    status: Literal[
        "disabled",
        "retrieved_with_records",
        "retrieved_empty",
        "unavailable",
        "error",
    ]
    records: list[MemoryRecord] = Field(default_factory=list)
    retrieved_count: int = Field(ge=0)
    retrieved_memory_ids: list[str] = Field(default_factory=list)
    retrieved_namespaces: list[str] = Field(default_factory=list)
    query_evidence_keys: list[str] = Field(default_factory=list)
    match_reasons: dict[str, list[str]] = Field(default_factory=dict)
    duration_ms: float = Field(default=0.0, ge=0.0)
    adapter_version: str
