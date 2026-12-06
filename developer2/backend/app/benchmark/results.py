"""Typed replay output and trace schemas for Phase 6 benchmarking."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.benchmark.agent_executor import AgentCoverageSummary
from app.benchmark.context_builder import ContextProvenance
from app.schemas.contracts import (
    AgentId,
    BenchmarkContract,
    BenchmarkMode,
    SignalContract,
    UTCDatetime,
)


class RetrievalTraceMetadata(BaseModel):
    """Per-event memory retrieval audit record."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool
    status: Literal[
        "disabled",
        "retrieved_with_records",
        "retrieved_empty",
        "unavailable",
        "error",
    ]
    retrieved_count: int = Field(ge=0)
    retrieved_memory_ids: list[str] = Field(default_factory=list)
    retrieved_namespaces: list[str] = Field(default_factory=list)
    query_evidence_keys: list[str] = Field(default_factory=list)
    duration_ms: float = Field(default=0.0, ge=0.0)
    adapter_version: str


class ReplayTraceRecord(BaseModel):
    """Persisted raw execution record for one replayed EventContract."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    sequence_index: int = Field(ge=0)
    event_id: str
    event_timestamp: UTCDatetime
    account_id: str
    agent_id: AgentId | None = None
    execution_status: Literal[
        "executed",
        "unsupported_agent_missing",
        "agent_error",
    ]
    signals: list[SignalContract] = Field(default_factory=list)
    retrieval: RetrievalTraceMetadata
    context_provenance: ContextProvenance
    error_message: str | None = None


class SingleReplayOutput(BaseModel):
    """Complete deterministic output from replaying a dataset in one mode."""

    model_config = ConfigDict(extra="forbid")

    benchmark: BenchmarkContract
    dataset_metadata: dict[str, str | int | None]
    agent_coverage: AgentCoverageSummary
    execution_summary: dict[str, int | str | bool]
    replay_output_hash: str
    traces: list[ReplayTraceRecord]
    error_detail: str | None = None


class PairedExperimentOutput(BaseModel):
    """Output from a controlled paired `no_memory` vs `shared_memory` experiment."""

    model_config = ConfigDict(extra="forbid")

    experiment_id: str
    dataset_metadata: dict[str, str | int | None]
    run_no_memory: SingleReplayOutput
    run_shared_memory: SingleReplayOutput
    agent_coverage: AgentCoverageSummary
    experimental_invariants: dict[str, bool | str]


def build_operational_metrics(
    *,
    mode: BenchmarkMode,
    event_count: int,
    processed_event_count: int,
    unsupported_event_count: int,
    emitted_signal_count: int,
    memory_retrieval_attempts: int,
    memory_hits_with_records: int,
    memory_records_written: int,
    agent_error_count: int,
) -> dict[str, float | int | str | bool | None]:
    """Return flat scalar operational counters valid under `benchmark.schema.json`."""
    return {
        "mode": str(mode),
        "event_count": event_count,
        "processed_event_count": processed_event_count,
        "unsupported_event_count": unsupported_event_count,
        "emitted_signal_count": emitted_signal_count,
        "memory_retrieval_attempts": memory_retrieval_attempts,
        "memory_hits_with_records": memory_hits_with_records,
        "memory_records_written": memory_records_written,
        "agent_error_count": agent_error_count,
    }
