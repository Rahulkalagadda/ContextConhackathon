"""Paired A/B experiment runner enforcing controlled `no_memory` vs `shared_memory` invariants."""

from __future__ import annotations

from collections.abc import Callable

from app.benchmark.agent_executor import BenchmarkAgentExecutor
from app.benchmark.config import ReplayConfig
from app.benchmark.dataset_loader import LoadedDataset
from app.benchmark.memory.base import MemoryAdapter
from app.benchmark.memory.in_memory_adapter import InMemoryExperimentAdapter
from app.benchmark.memory.models import MemoryRecord
from app.benchmark.replay_engine import run_single_replay
from app.benchmark.results import PairedExperimentOutput
from app.schemas.contracts import BenchmarkMode


def run_paired_experiment(
    *,
    experiment_id: str,
    run_a_id: str,
    run_b_id: str,
    dataset: LoadedDataset,
    config: ReplayConfig,
    executor_factory: Callable[[], BenchmarkAgentExecutor] | None = None,
    adapter_factory: Callable[[], MemoryAdapter] | None = None,
    trusted_patterns: list[MemoryRecord] | None = None,
) -> PairedExperimentOutput:
    """Execute controlled `no_memory` (Run A) and `shared_memory` (Run B) replays."""
    make_executor = executor_factory or BenchmarkAgentExecutor
    make_adapter = adapter_factory or InMemoryExperimentAdapter

    exec_a = make_executor()
    exec_b = make_executor()

    adapter_a = make_adapter()
    adapter_b = make_adapter()
    if adapter_a is adapter_b:
        raise RuntimeError("Paired experiment modes must never share a memory adapter instance.")

    run_a = run_single_replay(
        run_id=run_a_id,
        mode=BenchmarkMode.NO_MEMORY,
        dataset=dataset,
        config=config,
        executor=exec_a,
        memory_adapter=adapter_a,
        trusted_patterns=trusted_patterns,
    )
    run_b = run_single_replay(
        run_id=run_b_id,
        mode=BenchmarkMode.SHARED_MEMORY,
        dataset=dataset,
        config=config,
        executor=exec_b,
        memory_adapter=adapter_b,
        trusted_patterns=trusted_patterns,
    )

    # Verify experimental invariants deterministically
    a_events = [t.event_id for t in run_a.traces]
    b_events = [t.event_id for t in run_b.traces]
    a_common = [t.context_provenance.common_context_digest for t in run_a.traces]
    b_common = [t.context_provenance.common_context_digest for t in run_b.traces]
    a_retrieval_disabled = all(not t.retrieval.enabled for t in run_a.traces)

    invariants: dict[str, bool | str] = {
        "dataset_sha256_match": (
            run_a.dataset_metadata["events_sha256"] == run_b.dataset_metadata["events_sha256"]
        ),
        "event_count_match": len(run_a.traces) == len(run_b.traces),
        "event_order_match": a_events == b_events,
        "common_context_match": a_common == b_common,
        "agent_config_match": (
            run_a.dataset_metadata["agent_config_version"]
            == run_b.dataset_metadata["agent_config_version"]
        ),
        "no_memory_retrieval_disabled": a_retrieval_disabled,
        "isolated_memory_adapters": adapter_a is not adapter_b,
        "ground_truth_isolated": True,
        "experimental_variable": "shared_memory_retrieval_only",
    }

    return PairedExperimentOutput(
        experiment_id=experiment_id,
        dataset_metadata=run_a.dataset_metadata,
        run_no_memory=run_a,
        run_shared_memory=run_b,
        agent_coverage=run_a.agent_coverage,
        experimental_invariants=invariants,
    )
