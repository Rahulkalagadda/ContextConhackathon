"""Deterministic synthetic dataset and attack-scenario generator for TrailGuard."""

from app.generation.config import (
    GENERATOR_VERSION,
    DatasetGenerationConfig,
    ScenarioType,
)
from app.generation.ground_truth import (
    FORBIDDEN_EVENT_GROUND_TRUTH_KEYS,
    GroundTruthDataset,
    GroundTruthScenarioRecord,
)
from app.generation.validation import validate_generated_dataset

__all__ = [
    "FORBIDDEN_EVENT_GROUND_TRUTH_KEYS",
    "GENERATOR_VERSION",
    "DatasetGenerationConfig",
    "GroundTruthDataset",
    "GroundTruthScenarioRecord",
    "ScenarioType",
    "validate_generated_dataset",
]
