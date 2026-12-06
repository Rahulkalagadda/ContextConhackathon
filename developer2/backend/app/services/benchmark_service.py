"""Service orchestration for Phase 6 Benchmark Replay and A/B experiments."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.benchmark.agent_executor import (
    AgentCoverageSummary,
    BenchmarkAgentExecutor,
)
from app.benchmark.config import ReplayConfig
from app.benchmark.dataset_loader import (
    DatasetCatalogEntry,
    list_available_datasets,
    load_dataset,
)
from app.benchmark.experiment_runner import run_paired_experiment
from app.benchmark.memory.fixture_adapter import TrustedPatternFixtureAdapter
from app.benchmark.replay_engine import run_single_replay
from app.repositories import BenchmarkRepository
from app.schemas.benchmark import (
    BenchmarkCompareRequest,
    BenchmarkCompareResponse,
    BenchmarkResultsResponse,
    BenchmarkRunRequest,
)
from app.schemas.contracts import BenchmarkContract, BenchmarkMode
from app.services.investigation_service import ResourceNotFoundError


class BenchmarkService:
    """Orchestrates dataset loading, synchronous A/B replay, and SQLite persistence."""

    def __init__(
        self,
        *,
        repository: BenchmarkRepository,
        fixtures_dir: Path,
        executor: BenchmarkAgentExecutor | None = None,
        trusted_patterns_path: Path | None = None,
    ) -> None:
        self._repo = repository
        self._fixtures_dir = fixtures_dir
        self._executor = executor
        self._trusted_patterns_path = trusted_patterns_path

    def list_datasets(self) -> list[DatasetCatalogEntry]:
        """List valid datasets inside the permitted fixtures directory."""
        return list_available_datasets(self._fixtures_dir)

    def run_single(self, request: BenchmarkRunRequest) -> BenchmarkContract:
        """Load dataset, run one replay mode synchronously, and persist run + traces."""
        dataset = load_dataset(self._fixtures_dir, request.dataset_id)
        cfg = ReplayConfig(
            dataset_id=request.dataset_id,
            require_all_agents=request.require_all_agents,
            max_retrieval_results=request.max_retrieval_results,
        )
        trusted = TrustedPatternFixtureAdapter(self._trusted_patterns_path).load_trusted_patterns()
        run_id = f"run_{request.mode}_{uuid.uuid4().hex[:10]}"

        output = run_single_replay(
            run_id=run_id,
            mode=BenchmarkMode(request.mode),
            dataset=dataset,
            config=cfg,
            executor=self._executor,
            trusted_patterns=trusted,
        )
        return self._repo.save_single_run(output)

    def run_compare(self, request: BenchmarkCompareRequest) -> BenchmarkCompareResponse:
        """Execute controlled paired `no_memory` vs `shared_memory` experiment and persist."""
        dataset = load_dataset(self._fixtures_dir, request.dataset_id)
        cfg = ReplayConfig(
            dataset_id=request.dataset_id,
            require_all_agents=request.require_all_agents,
            max_retrieval_results=request.max_retrieval_results,
        )
        trusted = TrustedPatternFixtureAdapter(self._trusted_patterns_path).load_trusted_patterns()
        experiment_id = f"exp_{uuid.uuid4().hex[:10]}"
        run_a_id = f"run_no_memory_{uuid.uuid4().hex[:10]}"
        run_b_id = f"run_shared_memory_{uuid.uuid4().hex[:10]}"

        executor_factory = (lambda: self._executor) if self._executor is not None else None
        exp_out = run_paired_experiment(
            experiment_id=experiment_id,
            run_a_id=run_a_id,
            run_b_id=run_b_id,
            dataset=dataset,
            config=cfg,
            executor_factory=executor_factory,
            trusted_patterns=trusted,
        )
        run_a, run_b = self._repo.save_paired_experiment(exp_out)

        return BenchmarkCompareResponse(
            experiment_id=exp_out.experiment_id,
            dataset_metadata=exp_out.dataset_metadata,
            run_no_memory=run_a,
            run_shared_memory=run_b,
            agent_coverage=exp_out.agent_coverage,
            execution_summaries={
                "no_memory": exp_out.run_no_memory.execution_summary,
                "shared_memory": exp_out.run_shared_memory.execution_summary,
            },
            replay_output_hashes={
                "no_memory": exp_out.run_no_memory.replay_output_hash,
                "shared_memory": exp_out.run_shared_memory.replay_output_hash,
            },
            experimental_invariants=exp_out.experimental_invariants,
        )

    def list_runs(
        self,
        *,
        mode: str | None = None,
        status: str | None = None,
        dataset_id: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[BenchmarkContract], int]:
        """List persisted benchmark runs with bounded pagination."""
        return self._repo.list_runs_paginated(
            mode=mode,
            status=status,
            dataset_id=dataset_id,
            limit=limit,
            offset=offset,
        )

    def get_run(self, run_id: str) -> BenchmarkContract:
        """Retrieve a canonical BenchmarkContract by run_id."""
        item = self._repo.get_run(run_id)
        if item is None:
            raise ResourceNotFoundError(f"Benchmark run '{run_id}' not found.")
        return item

    def get_run_results(
        self,
        run_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> BenchmarkResultsResponse:
        """Retrieve paginated raw replay traces and metadata for a run."""
        pair = self._repo.get_run_with_metadata(run_id)
        if pair is None:
            raise ResourceNotFoundError(f"Benchmark run '{run_id}' not found.")
        run_contract, meta = pair
        traces, total = self._repo.list_traces_paginated(run_id, limit=limit, offset=offset)
        return BenchmarkResultsResponse(
            run_id=run_contract.run_id,
            mode=BenchmarkMode(run_contract.mode),
            status=run_contract.status,
            dataset_metadata=meta["dataset_metadata"],
            agent_coverage=AgentCoverageSummary.model_validate(meta["agent_coverage"]),
            replay_output_hash=meta.get("replay_output_hash"),
            items=traces,
            total=total,
        )

    def get_experiment(self, experiment_id: str) -> BenchmarkCompareResponse:
        """Retrieve a persisted paired A/B experiment by experiment_id."""
        data = self._repo.get_experiment(experiment_id)
        if data is None:
            raise ResourceNotFoundError(f"Benchmark experiment '{experiment_id}' not found.")
        return BenchmarkCompareResponse(**data)
