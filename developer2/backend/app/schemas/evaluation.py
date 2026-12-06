"""Request and response schemas for Phase 7 Evaluation API endpoints."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.benchmark.dataset_loader import DatasetCatalogEntry
from app.evaluation.models import EvaluationReportPayload
from app.schemas.contracts import SignalSeverity


class EvaluateExperimentRequest(BaseModel):
    """Request body for `POST /api/v1/benchmarks/experiments/{experiment_id}/evaluate`."""

    model_config = ConfigDict(extra="forbid")

    min_alert_severity: SignalSeverity = SignalSeverity.MEDIUM
    force_regenerate: bool = False


class EvaluationReportListResponse(BaseModel):
    """Paginated list envelope for persisted EvaluationReport payloads."""

    model_config = ConfigDict(extra="forbid")

    items: list[EvaluationReportPayload]
    total: int = Field(ge=0)
    source: str = "database"
    api_version: str = "v1"


class EvaluationDatasetListResponse(BaseModel):
    """Canonical evaluation dataset registry response (excludes temporary run dirs)."""

    model_config = ConfigDict(extra="forbid")

    datasets: list[DatasetCatalogEntry]
    allowlist: list[str]
    api_version: str = "v1"
