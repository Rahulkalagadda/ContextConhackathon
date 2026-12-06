"""Configuration, dataset registry allowlist, and versioning for Phase 7 evaluation."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.schemas.contracts import SignalSeverity

EVALUATION_VERSION = "dev2-eval-v1.0"

# Canonical evaluation datasets; temporary reproducibility folders (e.g. test-run-*)
# are excluded from canonical evaluation listings unless explicitly registered.
CANONICAL_DATASET_ALLOWLIST: frozenset[str] = frozenset({"generated"})


class EvaluationConfig(BaseModel):
    """Deterministic configuration governing how signals map to predictions."""

    model_config = ConfigDict(extra="forbid")

    min_alert_severity: SignalSeverity = SignalSeverity.MEDIUM
    require_valid_ground_truth: bool = True
    canonical_datasets: frozenset[str] = CANONICAL_DATASET_ALLOWLIST
