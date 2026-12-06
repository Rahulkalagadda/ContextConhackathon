"""SQLite ORM table definitions for Developer 2 isolated persistence."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utc_now_z() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class ServiceMetadataModel(Base):
    """Minimal key-value metadata table verifying isolated Developer 2 SQLite initialization."""

    __tablename__ = "dev2_service_metadata"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(String(512))
    updated_at: Mapped[str] = mapped_column(String(64))


class InvestigationModel(Base):
    """Persisted Investigation records aligned to `contracts/investigation.schema.json`."""

    __tablename__ = "investigations"

    investigation_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    account_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    risk_band: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    recommendation: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    timeline_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    # Internal persistence metadata only; never exposed in canonical contract serialization.
    persisted_at: Mapped[str] = mapped_column(String(64), default=_utc_now_z, nullable=False)
    updated_at: Mapped[str] = mapped_column(
        String(64),
        default=_utc_now_z,
        onupdate=_utc_now_z,
        nullable=False,
    )


class AuditModel(Base):
    """Persisted Decision Audit traces aligned to `contracts/audit.schema.json`."""

    __tablename__ = "audits"

    trace_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    rule_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    recommendation: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    event_ids_json: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    signal_ids_json: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    memory_refs_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    score_components_json: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    # Internal persistence metadata only; never exposed in canonical contract serialization.
    persisted_at: Mapped[str] = mapped_column(String(64), default=_utc_now_z, nullable=False)


class BenchmarkRunModel(Base):
    """Persisted benchmark runs aligned to `contracts/benchmark.schema.json`."""

    __tablename__ = "benchmark_runs"

    run_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    experiment_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    dataset_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    mode: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    progress: Mapped[float] = mapped_column(Float, nullable=False)
    report_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    # Internal persistence metadata only; never exposed in canonical contract serialization.
    persisted_at: Mapped[str] = mapped_column(String(64), default=_utc_now_z, nullable=False)


class BenchmarkExperimentModel(Base):
    """Persisted paired A/B benchmark experiments comparing `no_memory` vs `shared_memory`."""

    __tablename__ = "benchmark_experiments"

    experiment_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    run_a_id: Mapped[str] = mapped_column(String(128), nullable=False)
    run_b_id: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    persisted_at: Mapped[str] = mapped_column(String(64), default=_utc_now_z, nullable=False)


class ReplayTraceModel(Base):
    """Persisted per-event execution traces for Phase 7 evaluation without re-running agents."""

    __tablename__ = "replay_traces"
    __table_args__ = (UniqueConstraint("run_id", "sequence_index", name="uq_run_seq"),)

    trace_pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    sequence_index: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    event_timestamp: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    account_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    agent_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    execution_status: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    signals_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    retrieval_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    context_provenance_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(512), nullable=True)


class EvaluationReportModel(Base):
    """Persisted Phase 7 evaluation reports comparing `no_memory` vs `shared_memory`."""

    __tablename__ = "evaluation_reports"

    report_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    experiment_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    dataset_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    evaluation_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    generated_at: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    comparison_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    report_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    report_files_json: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)

    # Internal persistence metadata only.
    persisted_at: Mapped[str] = mapped_column(String(64), default=_utc_now_z, nullable=False)
