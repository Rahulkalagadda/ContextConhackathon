"""Frozen SentinelX Phase 1 shared data contracts (Pydantic v2).

These models mirror the canonical JSON Schemas in `/contracts/*.schema.json`
and the TypeScript definitions in `frontend/types/contracts.ts`.
Keep this module free of business logic so Developer 1 and Developer 2 can
develop and integrate independently.
"""

from __future__ import annotations

import ipaddress
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    field_validator,
)


def _validate_utc_datetime(value: datetime) -> datetime:
    """Require timezone-aware UTC timestamps and normalize to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must include an explicit UTC timezone ('Z' or '+00:00').")
    if value.utcoffset() != timedelta(0):
        raise ValueError("Timestamp must be in UTC (offset +00:00 / 'Z').")
    return value.astimezone(timezone.utc)


def _serialize_utc_datetime(value: datetime) -> str:
    """Serialize UTC datetimes consistently with trailing 'Z'."""
    utc_dt = value.astimezone(timezone.utc)
    if utc_dt.microsecond:
        return utc_dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")


UTCDatetime = Annotated[
    datetime,
    AfterValidator(_validate_utc_datetime),
    PlainSerializer(_serialize_utc_datetime, return_type=str, when_used="json"),
]


def _require_non_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("Value must not be blank or whitespace only.")
    return value


NonEmptyStr = Annotated[str, Field(min_length=1), AfterValidator(_require_non_blank)]


class EventType(StrEnum):
    LOGIN_ATTEMPT = "login_attempt"
    DEVICE_CHANGE = "device_change"
    PASSWORD_RESET = "password_reset"
    TRANSACTION_INITIATED = "transaction_initiated"
    SUPPORT_TICKET = "support_ticket"
    MFA_CHALLENGE = "mfa_challenge"


class Channel(StrEnum):
    WEB = "web"
    MOBILE_IOS = "mobile_ios"
    MOBILE_ANDROID = "mobile_android"
    API = "api"
    SUPPORT_PORTAL = "support_portal"


class AgentId(StrEnum):
    LOGIN_AGENT = "login_agent"
    DEVICE_AGENT = "device_agent"
    TRANSACTION_AGENT = "transaction_agent"
    SUPPORT_AGENT = "support_agent"


class SignalSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RecommendedAction(StrEnum):
    ALLOW = "allow"
    MONITOR = "monitor"
    STEP_UP_MFA = "step_up_mfa"
    TEMPORARY_LOCK = "temporary_lock"
    ESCALATE_REVIEW = "escalate_review"


class RiskBand(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class InvestigationStatus(StrEnum):
    OPEN = "open"
    MONITORING = "monitoring"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class BenchmarkMode(StrEnum):
    NO_MEMORY = "no_memory"
    SHARED_MEMORY = "shared_memory"


class BenchmarkStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class RelatedEntityType(StrEnum):
    ACCOUNT = "account"
    DEVICE = "device"
    IP_ADDRESS = "ip_address"
    SESSION = "session"
    TICKET = "ticket"


class MemoryNamespace(StrEnum):
    RAW_SIGNALS = "SentinelX-Raw-Signals"
    CONFIRMED_PATTERNS = "SentinelX-Confirmed-Patterns"


class ContractModel(BaseModel):
    """Base contract model enforcing strict schema boundaries."""

    model_config = ConfigDict(extra="forbid", use_enum_values=True)


class SignalEvidence(ContractModel):
    key: NonEmptyStr
    value: str | int | float | bool
    description: NonEmptyStr


class RelatedEntity(ContractModel):
    entity_type: RelatedEntityType
    entity_id: NonEmptyStr
    relationship: NonEmptyStr


class InvestigationTimelineEntry(ContractModel):
    timestamp: UTCDatetime
    actor: NonEmptyStr
    event_summary: NonEmptyStr
    ref_id: str | None = None

    @field_validator("ref_id")
    @classmethod
    def validate_optional_ref_id(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("ref_id must not be blank when provided.")
        return value


class MemoryReference(ContractModel):
    namespace: MemoryNamespace
    memory_id: NonEmptyStr
    summary: NonEmptyStr


class EventContract(ContractModel):
    """Canonical inbound telemetry event contract (`contracts/event.schema.json`)."""

    event_id: NonEmptyStr
    account_id: NonEmptyStr
    event_type: EventType
    event_timestamp: UTCDatetime
    channel: Channel
    device_id: str | None = None
    ip_address: str | None = None
    attributes: dict[str, Any]

    @field_validator("device_id")
    @classmethod
    def validate_device_id(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("device_id must not be blank when provided.")
        return value

    @field_validator("ip_address")
    @classmethod
    def validate_ip_address(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("ip_address must not be blank when provided.")
        return str(ipaddress.ip_address(stripped))


class SignalContract(ContractModel):
    """Canonical domain-agent signal contract (`contracts/signal.schema.json`)."""

    signal_id: NonEmptyStr
    agent_id: AgentId
    account_id: NonEmptyStr
    event_id: NonEmptyStr
    signal_type: NonEmptyStr
    severity: SignalSeverity
    confidence: float = Field(ge=0.0, le=1.0)
    observed_at: UTCDatetime
    evidence: list[SignalEvidence]
    related_entities: list[RelatedEntity]
    recommended_action: RecommendedAction


class InvestigationContract(ContractModel):
    """Canonical investigation record contract (`contracts/investigation.schema.json`)."""

    investigation_id: NonEmptyStr
    account_id: NonEmptyStr
    risk_score: float = Field(ge=0.0, le=100.0)
    risk_band: RiskBand
    status: InvestigationStatus
    timeline: list[InvestigationTimelineEntry]
    recommendation: RecommendedAction


class AuditContract(ContractModel):
    """Canonical decision audit trace contract (`contracts/audit.schema.json`)."""

    trace_id: NonEmptyStr
    event_ids: list[NonEmptyStr]
    signal_ids: list[NonEmptyStr]
    memory_refs: list[MemoryReference]
    score_components: dict[str, float]
    rule_version: NonEmptyStr
    recommendation: RecommendedAction
    created_at: UTCDatetime

    @field_validator("score_components")
    @classmethod
    def validate_score_components(cls, value: dict[str, float]) -> dict[str, float]:
        for key, component_score in value.items():
            if not key.strip():
                raise ValueError("score_components keys must not be blank.")
            if component_score < 0.0:
                raise ValueError(
                    f"score_components['{key}'] must be >= 0.0, got {component_score}."
                )
        return value


class BenchmarkContract(ContractModel):
    """Canonical benchmark run contract (`contracts/benchmark.schema.json`)."""

    run_id: NonEmptyStr
    mode: BenchmarkMode
    status: BenchmarkStatus
    metrics: dict[str, float | int | str | bool | None]
    progress: float = Field(ge=0.0, le=100.0)
    report_url: str | None = None

    @field_validator("report_url")
    @classmethod
    def validate_report_url(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("report_url must not be blank when provided.")
        return value
