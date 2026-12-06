"""API routes for Phase 7 Evaluation Metrics and Benchmark Reports under /api/v1/benchmarks."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.evaluation.config import CANONICAL_DATASET_ALLOWLIST
from app.evaluation.ground_truth_loader import GroundTruthIntegrityError
from app.evaluation.models import EvaluationReportPayload
from app.repositories import BenchmarkRepository, EvaluationRepository
from app.schemas.evaluation import (
    EvaluateExperimentRequest,
    EvaluationDatasetListResponse,
    EvaluationReportListResponse,
)
from app.services import EvaluationService, ResourceNotFoundError

router = APIRouter(prefix="/benchmarks", tags=["v1-evaluations"])


def _service(db: Session, settings: Settings) -> EvaluationService:
    return EvaluationService(
        benchmark_repo=BenchmarkRepository(db),
        evaluation_repo=EvaluationRepository(db),
        fixtures_dir=settings.fixtures_dir,
        reports_dir=settings.reports_dir,
    )


@router.get(
    "/evaluation-datasets",
    response_model=EvaluationDatasetListResponse,
    summary="List canonical evaluation datasets (excludes temporary reproducibility directories)",
)
def list_canonical_evaluation_datasets(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvaluationDatasetListResponse:
    datasets = _service(db, settings).list_canonical_datasets()
    return EvaluationDatasetListResponse(
        datasets=datasets,
        allowlist=sorted(CANONICAL_DATASET_ALLOWLIST),
        api_version="v1",
    )


@router.post(
    "/experiments/{experiment_id}/evaluate",
    response_model=EvaluationReportPayload,
    status_code=status.HTTP_201_CREATED,
    summary="Evaluate both runs of an existing paired A/B experiment against ground truth",
)
def evaluate_experiment(
    experiment_id: str,
    payload: EvaluateExperimentRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvaluationReportPayload:
    req = payload or EvaluateExperimentRequest()
    try:
        return _service(db, settings).evaluate_experiment(
            experiment_id=experiment_id,
            min_alert_severity=req.min_alert_severity,
            force_regenerate=req.force_regenerate,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except GroundTruthIntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/experiments/{experiment_id}/evaluation",
    response_model=EvaluationReportPayload,
    summary="Retrieve the persisted evaluation comparison for a paired experiment",
)
def get_experiment_evaluation(
    experiment_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvaluationReportPayload:
    try:
        return _service(db, settings).get_experiment_evaluation(experiment_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/evaluations",
    response_model=EvaluationReportListResponse,
    summary="List persisted evaluation reports with filtering and pagination",
)
def list_evaluation_reports(
    experiment_id: str | None = Query(default=None, min_length=1),
    dataset_id: str | None = Query(default=None, min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvaluationReportListResponse:
    items, total = _service(db, settings).list_reports(
        experiment_id=experiment_id,
        dataset_id=dataset_id,
        limit=limit,
        offset=offset,
    )
    return EvaluationReportListResponse(
        items=items,
        total=total,
        source="database",
        api_version="v1",
    )


@router.get(
    "/evaluations/{report_id}",
    response_model=EvaluationReportPayload,
    summary="Retrieve a persisted JSON evaluation report by report_id",
)
def get_evaluation_report(
    report_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvaluationReportPayload:
    try:
        return _service(db, settings).get_report(report_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/evaluations/{report_id}/export",
    summary="Download evaluation report in JSON, CSV, or Markdown format",
)
def export_evaluation_report(
    report_id: str,
    format: Literal["json", "csv", "markdown"] = Query(default="json"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    try:
        content, media_type, filename = _service(db, settings).export_report(report_id, format)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
