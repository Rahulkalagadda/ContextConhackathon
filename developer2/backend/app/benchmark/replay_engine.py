"""Deterministic single-mode replay engine for TrailGuard Phase 6."""

from __future__ import annotations

import hashlib
import json

from app.benchmark.agent_executor import BenchmarkAgentExecutor
from app.benchmark.config import (
    AGENT_CONFIG_VERSION,
    REPLAY_ENGINE_VERSION,
    ReplayConfig,
)
from app.benchmark.context_builder import ReplayContextTracker, build_agent_contexts
from app.benchmark.dataset_loader import LoadedDataset
from app.benchmark.memory.base import MemoryAdapter
from app.benchmark.memory.in_memory_adapter import InMemoryExperimentAdapter
from app.benchmark.memory.models import MemoryRecord
from app.benchmark.memory.retrieval import (
    build_raw_signal_memory_record,
    retrieve_for_event,
)
from app.benchmark.results import (
    ReplayTraceRecord,
    RetrievalTraceMetadata,
    SingleReplayOutput,
    build_operational_metrics,
)
from app.schemas.contracts import BenchmarkContract, BenchmarkMode, BenchmarkStatus


class ReplayExecutionError(Exception):
    """Raised when an unrecoverable error halts deterministic replay."""

    def __init__(self, message: str, *, event_id: str | None = None) -> None:
        super().__init__(message)
        self.event_id = event_id


def _digest_json(obj: object) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def run_single_replay(
    *,
    run_id: str,
    mode: BenchmarkMode,
    dataset: LoadedDataset,
    config: ReplayConfig,
    executor: BenchmarkAgentExecutor | None = None,
    memory_adapter: MemoryAdapter | None = None,
    trusted_patterns: list[MemoryRecord] | None = None,
) -> SingleReplayOutput:
    """Replay `dataset.events` deterministically under `no_memory` or `shared_memory`."""
    active_executor = executor or BenchmarkAgentExecutor()
    active_executor.validate_coverage_requirement(require_all_agents=config.require_all_agents)

    adapter: MemoryAdapter = memory_adapter or InMemoryExperimentAdapter()
    adapter.reset()
    for pat in trusted_patterns or ():
        adapter.write(pat)

    retrieval_enabled = str(mode) == str(BenchmarkMode.SHARED_MEMORY)
    tracker = ReplayContextTracker()
    traces: list[ReplayTraceRecord] = []

    processed_event_count = 0
    unsupported_event_count = 0
    emitted_signal_count = 0
    memory_retrieval_attempts = 0
    memory_hits_with_records = 0
    memory_records_written = 0
    agent_error_count = 0

    canonical_hash_rows: list[dict[str, object]] = []

    for seq_idx, event in enumerate(dataset.events):
        common_parts = tracker.build_common_parts(event)
        common_digest = _digest_json(
            {
                "account_id": event.account_id,
                "prior_ids": [e.event_id for e in common_parts["prior_events"]],
                "known_devices": common_parts["known_device_ids"],
                "known_ips": common_parts["known_ip_addresses"],
                "established_channels": common_parts["established_support_channels"],
            }
        )

        eligible = active_executor.is_event_supported(event)
        if eligible:
            retrieval_outcome = retrieve_for_event(
                adapter=adapter,
                event=event,
                enabled=retrieval_enabled,
                allowed_namespaces=config.allowed_namespaces,
                max_results=config.max_retrieval_results,
            )
            if retrieval_enabled:
                memory_retrieval_attempts += 1
                if retrieval_outcome.status == "retrieved_with_records":
                    memory_hits_with_records += 1
        else:
            retrieval_outcome = retrieve_for_event(
                adapter=adapter,
                event=event,
                enabled=False,
                allowed_namespaces=config.allowed_namespaces,
                max_results=config.max_retrieval_results,
            )

        tx_ctx, sup_ctx, shared_records, provenance = build_agent_contexts(
            event=event,
            common_parts=common_parts,
            retrieval_outcome=retrieval_outcome,
            common_context_digest=common_digest,
        )

        outcome = active_executor.execute(
            event=event,
            tx_context=tx_ctx,
            sup_context=sup_ctx,
            prior_events=common_parts["prior_events"],
            shared_memory_records=shared_records,
        )

        if outcome.execution_status == "executed":
            processed_event_count += 1
            emitted_signal_count += len(outcome.signals)
            # Identical memory-write policy AFTER executing agent in both modes
            for sig in outcome.signals:
                mem_rec = build_raw_signal_memory_record(sig, event)
                if adapter.write(mem_rec):
                    memory_records_written += 1
        elif outcome.execution_status == "unsupported_agent_missing":
            unsupported_event_count += 1
        else:
            agent_error_count += 1

        tracker.record_processed_event(event)

        trace = ReplayTraceRecord(
            run_id=run_id,
            sequence_index=seq_idx,
            event_id=event.event_id,
            event_timestamp=event.event_timestamp,
            account_id=event.account_id,
            agent_id=outcome.agent_id,
            execution_status=outcome.execution_status,
            signals=outcome.signals,
            retrieval=RetrievalTraceMetadata(
                enabled=retrieval_outcome.enabled,
                status=retrieval_outcome.status,
                retrieved_count=retrieval_outcome.retrieved_count,
                retrieved_memory_ids=retrieval_outcome.retrieved_memory_ids,
                retrieved_namespaces=retrieval_outcome.retrieved_namespaces,
                query_evidence_keys=retrieval_outcome.query_evidence_keys,
                duration_ms=retrieval_outcome.duration_ms,
                adapter_version=retrieval_outcome.adapter_version,
            ),
            context_provenance=provenance,
            error_message=outcome.error_message,
        )
        traces.append(trace)

        canonical_hash_rows.append(
            {
                "sequence_index": seq_idx,
                "event_id": event.event_id,
                "agent_id": str(outcome.agent_id) if outcome.agent_id else None,
                "execution_status": outcome.execution_status,
                "signals": [s.model_dump(mode="json") for s in outcome.signals],
                "retrieved_memory_ids": retrieval_outcome.retrieved_memory_ids,
                "common_context_digest": common_digest,
            }
        )

    run_status = (
        BenchmarkStatus.FAILED if agent_error_count > 0 else BenchmarkStatus.COMPLETED
    )
    progress = (
        round((len(traces) / dataset.event_count) * 100.0, 2)
        if dataset.event_count > 0
        else 100.0
    )
    if run_status == BenchmarkStatus.FAILED:
        progress = min(progress, 99.0)

    replay_output_hash = _digest_json(
        {
            "mode": str(mode),
            "dataset_sha256": dataset.events_sha256,
            "replay_engine_version": REPLAY_ENGINE_VERSION,
            "agent_config_version": AGENT_CONFIG_VERSION,
            "memory_adapter_version": adapter.adapter_version,
            "rows": canonical_hash_rows,
        }
    )

    metrics = build_operational_metrics(
        mode=mode,
        event_count=dataset.event_count,
        processed_event_count=processed_event_count,
        unsupported_event_count=unsupported_event_count,
        emitted_signal_count=emitted_signal_count,
        memory_retrieval_attempts=memory_retrieval_attempts,
        memory_hits_with_records=memory_hits_with_records,
        memory_records_written=memory_records_written,
        agent_error_count=agent_error_count,
    )

    benchmark = BenchmarkContract(
        run_id=run_id,
        mode=mode,
        status=run_status,
        metrics=metrics,
        progress=progress,
        report_url=None,
    )

    dataset_meta: dict[str, str | int | None] = {
        "dataset_id": dataset.dataset_id,
        "manifest_id": dataset.manifest_id,
        "events_sha256": dataset.events_sha256,
        "event_count": dataset.event_count,
        "account_count": dataset.account_count,
        "ordering_policy": dataset.ordering_policy,
        "replay_engine_version": REPLAY_ENGINE_VERSION,
        "agent_config_version": AGENT_CONFIG_VERSION,
        "memory_adapter_version": adapter.adapter_version,
    }

    coverage = active_executor.coverage_summary()
    exec_summary: dict[str, int | str | bool] = {
        "event_count": dataset.event_count,
        "processed_event_count": processed_event_count,
        "unsupported_event_count": unsupported_event_count,
        "emitted_signal_count": emitted_signal_count,
        "memory_retrieval_attempts": memory_retrieval_attempts,
        "memory_hits_with_records": memory_hits_with_records,
        "memory_records_written": memory_records_written,
        "agent_error_count": agent_error_count,
        "partial_coverage": coverage.partial_coverage,
    }

    err_detail = (
        f"{agent_error_count} agent execution error(s) encountered during replay."
        if agent_error_count > 0
        else None
    )

    return SingleReplayOutput(
        benchmark=benchmark,
        dataset_metadata=dataset_meta,
        agent_coverage=coverage,
        execution_summary=exec_summary,
        replay_output_hash=replay_output_hash,
        traces=traces,
        error_detail=err_detail,
    )
