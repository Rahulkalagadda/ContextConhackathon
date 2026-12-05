"""Phase 2 Developer 1 schemas for memory, correlation, verification, and risk."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.contracts import (
    AgentId,
    EventContract,
    MemoryNamespace,
    NonEmptyStr,
    RecommendedAction,
    RelatedEntity,
    RiskBand,
    SignalContract,
    SignalEvidence,
    SignalSeverity,
    UTCDatetime,
)

_FORBIDDEN_MEMORY_KEYS = frozenset(
    {
        "password",
        "raw_password",
        "secret",
        "api_key",
        "access_token",
        "refresh_token",
        "session_token",
        "card_number",
        "cvv",
        "ssn",
        "private_key",
    }
)


class StrictModel(BaseModel):
    """Base Phase 2 model disallowing undocumented keys."""

    model_config = ConfigDict(extra="forbid", use_enum_values=True)


# ---------------------------------------------------------------------------
# Collective Memory Datapacks (Raw Signals vs Confirmed Patterns)
# ---------------------------------------------------------------------------


class RawSignalMemoryRecord(StrictModel):
    """Provisional agent signal observation stored in `SentinelX-Raw-Signals`."""

    memory_id: NonEmptyStr
    datapack: Literal["SentinelX-Raw-Signals"] = MemoryNamespace.RAW_SIGNALS.value
    signal_id: NonEmptyStr
    account_id: NonEmptyStr
    agent_id: AgentId
    signal_type: NonEmptyStr
    severity: SignalSeverity
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[SignalEvidence]
    related_entities: list[RelatedEntity]
    observed_at: UTCDatetime
    source_event_ids: list[NonEmptyStr] = Field(min_length=1)
    status: Literal["provisional"] = "provisional"

    @field_validator("evidence")
    @classmethod
    def prevent_sensitive_evidence_keys(
        cls, items: list[SignalEvidence]
    ) -> list[SignalEvidence]:
        for item in items:
            normalized = item.key.strip().lower()
            if normalized in _FORBIDDEN_MEMORY_KEYS or any(
                token in normalized for token in ("password", "secret", "api_key", "token")
            ):
                raise ValueError(
                    f"Sensitive key '{item.key}' cannot be stored in SentinelX memory."
                )
        return items


class RelatedPatternIdentifiers(StrictModel):
    account_ids: list[NonEmptyStr] = Field(default_factory=list)
    device_ids: list[NonEmptyStr] = Field(default_factory=list)
    ip_addresses: list[NonEmptyStr] = Field(default_factory=list)


class PatternProvenance(StrictModel):
    correlation_id: str | None = None
    verified_by: NonEmptyStr
    rule_version: NonEmptyStr
    reason_codes: list[NonEmptyStr] = Field(min_length=1)
    evidence_summary: list[NonEmptyStr] = Field(default_factory=list)
    verified_at: UTCDatetime


class ConfirmedPatternMemoryRecord(StrictModel):
    """Verified fraud pattern stored exclusively in `SentinelX-Confirmed-Patterns`."""

    pattern_id: NonEmptyStr
    datapack: Literal["SentinelX-Confirmed-Patterns"] = (
        MemoryNamespace.CONFIRMED_PATTERNS.value
    )
    pattern_type: NonEmptyStr
    description: NonEmptyStr
    related_identifiers: RelatedPatternIdentifiers
    source_signal_ids: list[NonEmptyStr] = Field(min_length=1)
    source_event_ids: list[NonEmptyStr] = Field(min_length=1)
    verification_result: Literal["verified"] = "verified"
    verification_method: NonEmptyStr
    provenance: PatternProvenance
    confidence: float = Field(ge=0.0, le=1.0)
    created_at: UTCDatetime
    status: Literal["verified"] = "verified"


class RawSignalQuery(StrictModel):
    account_id: str | None = None
    agent_id: AgentId | None = None
    signal_type: str | None = None
    severity: SignalSeverity | None = None
    device_id: str | None = None
    ip_address: str | None = None
    query_text: str | None = None
    limit: int = Field(default=50, ge=1, le=500)


class ConfirmedPatternQuery(StrictModel):
    account_id: str | None = None
    device_id: str | None = None
    ip_address: str | None = None
    pattern_type: str | None = None
    query_text: str | None = None
    limit: int = Field(default=50, ge=1, le=500)


class MemoryProviderHealth(StrictModel):
    provider: Literal["mock", "meko"]
    requested_provider: Literal["mock", "meko"]
    fallback_active: bool
    configured: bool
    status: Literal["ready", "fallback_mock", "not_configured", "error"]
    datapacks: list[str]
    missing_requirements: list[str] = Field(default_factory=list)
    detail: str


# ---------------------------------------------------------------------------
# Correlation, Verification, and Deterministic Risk Scoring
# ---------------------------------------------------------------------------

CorrelationDimension = Literal[
    "same_account",
    "same_device",
    "same_ip",
    "shared_related_entity",
    "confirmed_pattern_match",
]

VerificationOutcome = Literal[
    "verified",
    "provisional",
    "rejected",
    "insufficient_evidence",
]


class CorrelationCandidate(StrictModel):
    correlation_id: NonEmptyStr
    account_id: str | None = None
    device_ids: list[NonEmptyStr] = Field(default_factory=list)
    ip_addresses: list[NonEmptyStr] = Field(default_factory=list)
    source_signal_ids: list[NonEmptyStr] = Field(min_length=1)
    source_event_ids: list[NonEmptyStr] = Field(min_length=1)
    agent_ids: list[AgentId] = Field(min_length=1)
    correlation_dimensions: list[CorrelationDimension] = Field(min_length=1)
    correlation_reasons: list[NonEmptyStr] = Field(min_length=1)
    matched_pattern_ids: list[NonEmptyStr] = Field(default_factory=list)
    correlation_confidence: float = Field(ge=0.0, le=1.0)
    window_minutes: int = Field(ge=1)
    window_start: UTCDatetime
    window_end: UTCDatetime
    verification_status: Literal["unverified"] = "unverified"


class CorrelationResult(StrictModel):
    candidates: list[CorrelationCandidate]
    uncorrelated_signal_ids: list[NonEmptyStr]
    total_signals_evaluated: int = Field(ge=0)
    window_minutes: int = Field(ge=1)


class VerificationProvenance(StrictModel):
    source_signal_ids: list[NonEmptyStr]
    source_event_ids: list[NonEmptyStr]
    matched_pattern_ids: list[NonEmptyStr] = Field(default_factory=list)
    verification_method: NonEmptyStr
    rule_version: NonEmptyStr
    evaluated_at: UTCDatetime


class VerificationDecisionResult(StrictModel):
    decision_id: NonEmptyStr
    correlation_id: NonEmptyStr
    outcome: VerificationOutcome
    reason_codes: list[NonEmptyStr] = Field(min_length=1)
    explanation: NonEmptyStr
    provenance: VerificationProvenance
    confirmed_pattern: ConfirmedPatternMemoryRecord | None = None
    created_new_pattern: bool = False


class RiskAssessment(StrictModel):
    assessment_id: NonEmptyStr
    account_id: str | None = None
    correlation_id: str | None = None
    risk_score: float = Field(ge=0.0, le=100.0)
    risk_band: RiskBand
    reason_codes: list[NonEmptyStr] = Field(min_length=1)
    score_components: dict[str, float]
    recommendation: RecommendedAction
    rule_version: NonEmptyStr
    evaluated_signal_ids: list[NonEmptyStr]
    matched_pattern_ids: list[NonEmptyStr] = Field(default_factory=list)
    assessed_at: UTCDatetime


# ---------------------------------------------------------------------------
# API Request / Response Payloads
# ---------------------------------------------------------------------------


class AgentAnalyzeRequest(StrictModel):
    events: list[EventContract] = Field(min_length=1)
    history_events: list[EventContract] = Field(default_factory=list)
    persist: bool = True
    write_to_raw_memory: bool = True


class AgentAnalyzeResponse(StrictModel):
    agent_id: AgentId
    events_analyzed: int = Field(ge=0)
    signals_generated: list[SignalContract]
    raw_memory_records_written: int = Field(ge=0)
    executed_at: UTCDatetime


class AgentStatusSummary(StrictModel):
    agent_id: AgentId
    name: NonEmptyStr
    owner: Literal["developer_1", "developer_2"]
    operational: bool
    status: Literal["active", "placeholder_dev2"]
    events_analyzed: int = Field(ge=0)
    signals_generated_count: int = Field(ge=0)
    latest_signal: SignalContract | None = None
    last_executed_at: UTCDatetime | None = None
    configured_rules: list[str] = Field(default_factory=list)
    notes: str


class AgentListResponse(StrictModel):
    agents: list[AgentStatusSummary]
    api_version: str = "v1"


class CorrelationAnalyzeRequest(StrictModel):
    signals: list[SignalContract] | None = None
    signal_ids: list[NonEmptyStr] | None = None
    window_minutes: int | None = Field(default=None, ge=1, le=1440)
    persist: bool = True


class CorrelationAnalyzeResponse(StrictModel):
    result: CorrelationResult
    persisted_candidates: int = Field(ge=0)


class VerificationRequest(StrictModel):
    correlation_id: str | None = None
    candidate: CorrelationCandidate | None = None
    signals: list[SignalContract] = Field(default_factory=list)
    persist: bool = True


class RiskScoreRequest(StrictModel):
    signals: list[SignalContract] | None = None
    signal_ids: list[NonEmptyStr] | None = None
    correlation_id: str | None = None
    correlation: CorrelationCandidate | None = None
    matched_pattern_ids: list[NonEmptyStr] | None = None
    persist: bool = True


class RawSignalListResponse(StrictModel):
    items: list[RawSignalMemoryRecord]
    total: int = Field(ge=0)
    datapack: Literal["SentinelX-Raw-Signals"] = MemoryNamespace.RAW_SIGNALS.value
    provider: Literal["mock", "meko"]


class ConfirmedPatternListResponse(StrictModel):
    items: list[ConfirmedPatternMemoryRecord]
    total: int = Field(ge=0)
    datapack: Literal["SentinelX-Confirmed-Patterns"] = (
        MemoryNamespace.CONFIRMED_PATTERNS.value
    )
    provider: Literal["mock", "meko"]


class IntelligenceSummaryResponse(StrictModel):
    events_processed: int = Field(ge=0)
    generated_signals: int = Field(ge=0)
    active_investigations: int = Field(ge=0)
    correlated_candidates: int = Field(ge=0)
    verified_patterns: int = Field(ge=0)
    risk_assessments_count: int = Field(ge=0)
    risk_distribution: dict[str, int]
    recent_events: list[EventContract]
    high_risk_alerts: list[SignalContract]
    latest_correlations: list[CorrelationCandidate]
    latest_verifications: list[VerificationDecisionResult]
    latest_risk_assessments: list[RiskAssessment]
    agent_statuses: list[AgentStatusSummary]
    memory_provider: MemoryProviderHealth
    simulated_data_notice: str
    generated_at: UTCDatetime
    metadata: dict[str, Any] = Field(default_factory=dict)
