"""Request and response schemas for Phase 6 Benchmark API endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.benchmark.agent_executor import AgentCoverageSummary
from app.benchmark.dataset_loader import DatasetCatalogEntry
from app.benchmark.results import ReplayTraceRecord
from app.schemas.contracts import BenchmarkContract, BenchmarkMode, BenchmarkStatus


class DatasetCatalogResponse(BaseModel):
    """List of safe datasets discovered in Developer 2's fixtures directory."""

    model_config = ConfigDict(extra="forbid")

    datasets: list[DatasetCatalogEntry]
    api_version: str = "v1"


class BenchmarkRunRequest(BaseModel):
    """Request body for `POST /api/v1/benchmarks/runs`."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(default="generated", min_length=1)
    mode: BenchmarkMode
    require_all_agents: bool = False
    max_retrieval_results: int = Field(default=10, ge=1, le=50)


class BenchmarkCompareRequest(BaseModel):
    """Request body for `POST /api/v1/benchmarks/compare`."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(default="generated", min_length=1)
    require_all_agents: bool = False
    max_retrieval_results: int = Field(default=10, ge=1, le=50)


class BenchmarkRunListResponse(BaseModel):
    """Standard paginated list envelope for canonical Benchmark contracts."""

    model_config = ConfigDict(extra="forbid")

    items: list[BenchmarkContract]
    total: int = Field(ge=0)
    source: str = "database"
    api_version: str = "v1"


class BenchmarkResultsResponse(BaseModel):
    """Paginated raw replay execution traces for one benchmark run."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    mode: BenchmarkMode
    status: BenchmarkStatus
    dataset_metadata: dict[str, Any]
    agent_coverage: AgentCoverageSummary
    replay_output_hash: str | None = None
    items: list[ReplayTraceRecord]
    total: int = Field(ge=0)
    source: str = "database"
    api_version: str = "v1"


class BenchmarkCompareResponse(BaseModel):
    """Paired A/B experiment response comparing `no_memory` vs `shared_memory`."""

    model_config = ConfigDict(extra="forbid")

    experiment_id: str
    dataset_metadata: dict[str, Any]
    run_no_memory: BenchmarkContract
    run_shared_memory: BenchmarkContract
    agent_coverage: AgentCoverageSummary
    execution_summaries: dict[str, Any]
    replay_output_hashes: dict[str, str | None]
    experimental_invariants: dict[str, bool | str]
    execution_model: str = "synchronous"
    api_version: str = "v1"
