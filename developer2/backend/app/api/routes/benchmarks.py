"""API routes for Phase 6 Benchmark Replay and paired A/B comparisons."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.benchmark.agent_executor import BenchmarkAgentExecutor, MissingAgentCoverageError
from app.benchmark.dataset_loader import DatasetAccessError, DatasetIntegrityError
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.repositories import BenchmarkRepository
from app.schemas.benchmark import (
    BenchmarkCompareRequest,
    BenchmarkCompareResponse,
    BenchmarkResultsResponse,
    BenchmarkRunListResponse,
    BenchmarkRunRequest,
    DatasetCatalogResponse,
)
from app.schemas.contracts import BenchmarkContract, BenchmarkMode, BenchmarkStatus
from app.services import BenchmarkService, ResourceNotFoundError

router = APIRouter(prefix="/benchmarks", tags=["v1-benchmarks"])


def get_benchmark_executor() -> BenchmarkAgentExecutor | None:
    """FastAPI dependency hook allowing tests or Phase 9 integration to inject Dev 1 adapters."""
    return None


def _service(
    db: Session,
    settings: Settings,
    executor: BenchmarkAgentExecutor | None = None,
) -> BenchmarkService:
    return BenchmarkService(
        repository=BenchmarkRepository(db),
        fixtures_dir=settings.fixtures_dir,
        executor=executor,
    )


@router.get(
    "/datasets",
    response_model=DatasetCatalogResponse,
    summary="List available benchmark datasets in the permitted fixtures directory",
)
def list_datasets(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DatasetCatalogResponse:
    entries = _service(db, settings).list_datasets()
    return DatasetCatalogResponse(datasets=entries, api_version="v1")


@router.post(
    "/runs",
    response_model=BenchmarkContract,
    status_code=status.HTTP_201_CREATED,
    summary="Execute a synchronous single-mode benchmark replay (`no_memory` or `shared_memory`)",
)
def create_benchmark_run(
    payload: BenchmarkRunRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    executor: BenchmarkAgentExecutor | None = Depends(get_benchmark_executor),
) -> BenchmarkContract:
    try:
        return _service(db, settings, executor).run_single(payload)
    except (DatasetAccessError, DatasetIntegrityError, MissingAgentCoverageError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/compare",
    response_model=BenchmarkCompareResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Execute a controlled paired `no_memory` vs `shared_memory` A/B benchmark",
)
def create_benchmark_comparison(
    payload: BenchmarkCompareRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    executor: BenchmarkAgentExecutor | None = Depends(get_benchmark_executor),
) -> BenchmarkCompareResponse:
    try:
        return _service(db, settings, executor).run_compare(payload)
    except (DatasetAccessError, DatasetIntegrityError, MissingAgentCoverageError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/runs",
    response_model=BenchmarkRunListResponse,
    summary="List persisted benchmark runs with bounded pagination",
)
def list_benchmark_runs(
    mode: BenchmarkMode | None = Query(default=None),
    status_filter: BenchmarkStatus | None = Query(default=None, alias="status"),
    dataset_id: str | None = Query(default=None, min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BenchmarkRunListResponse:
    items, total = _service(db, settings).list_runs(
        mode=str(mode) if mode is not None else None,
        status=str(status_filter) if status_filter is not None else None,
        dataset_id=dataset_id,
        limit=limit,
        offset=offset,
    )
    return BenchmarkRunListResponse(items=items, total=total, source="database", api_version="v1")


@router.get(
    "/runs/{run_id}",
    response_model=BenchmarkContract,
    summary="Retrieve a canonical Benchmark run by run_id",
)
def get_benchmark_run(
    run_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BenchmarkContract:
    try:
        return _service(db, settings).get_run(run_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/runs/{run_id}/results",
    response_model=BenchmarkResultsResponse,
    summary="Retrieve paginated raw replay execution traces for one benchmark run",
)
def get_benchmark_run_results(
    run_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BenchmarkResultsResponse:
    try:
        return _service(db, settings).get_run_results(run_id, limit=limit, offset=offset)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/experiments/{experiment_id}",
    response_model=BenchmarkCompareResponse,
    summary="Retrieve a paired A/B benchmark experiment by experiment_id",
)
def get_benchmark_experiment(
    experiment_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BenchmarkCompareResponse:
    try:
        return _service(db, settings).get_experiment(experiment_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
