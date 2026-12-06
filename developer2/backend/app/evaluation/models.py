"""Typed Pydantic v2 evaluation, comparison, and report models for Phase 7."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.contracts import BenchmarkMode, UTCDatetime


class ConfusionMatrix(BaseModel):
    """Event-level binary confusion matrix with explicit exclusion accounting."""

    model_config = ConfigDict(extra="forbid")

    tp: int = Field(ge=0)
    fp: int = Field(ge=0)
    tn: int = Field(ge=0)
    fn: int = Field(ge=0)
    evaluated_targets: int = Field(ge=0)
    excluded_targets: int = Field(ge=0)
    exclusion_reasons: dict[str, int] = Field(default_factory=dict)
    supported_events: int = Field(ge=0)
    unsupported_events: int = Field(ge=0)


class ClassificationMetrics(BaseModel):
    """Event-level binary classification metrics; undefined divisions are `None`."""

    model_config = ConfigDict(extra="forbid")

    precision: float | None = None
    recall: float | None = None
    false_positive_rate: float | None = None
    confusion_matrix: ConfusionMatrix


class ScenarioTimingMetrics(BaseModel):
    """Scenario-level attack detection, pre-takeover, early-step, and latency metrics."""

    model_config = ConfigDict(extra="forbid")

    total_attack_scenarios: int = Field(ge=0)
    evaluable_attack_scenarios: int = Field(ge=0)
    unevaluable_attack_scenarios: int = Field(ge=0)
    detected_attack_scenarios: int = Field(ge=0)
    attack_detection_rate: float | None = None

    takeover_evaluable_scenarios: int = Field(ge=0)
    unevaluable_takeover_scenarios: int = Field(ge=0)
    pre_takeover_detected_scenarios: int = Field(ge=0)
    pre_takeover_detection_rate: float | None = None

    early_detection_steps_mean: float | None = None
    early_detection_steps_median: float | None = None
    early_detection_samples: int = Field(ge=0)

    detection_latency_seconds_mean: float | None = None
    detection_latency_seconds_median: float | None = None
    earliest_detection_seconds: float | None = None
    latest_detection_seconds: float | None = None
    processing_latency_status: str = "unavailable_event_timestamps_only"


class MemoryEvaluationMetrics(BaseModel):
    """Memory retrieval and actual agent-context consumption metrics."""

    model_config = ConfigDict(extra="forbid")

    total_retrieval_queries: int = Field(ge=0)
    successful_queries: int = Field(ge=0)
    queries_with_records: int = Field(ge=0)
    retrieval_success_rate: float | None = None
    query_execution_success_rate: float | None = None
    average_records_retrieved: float | None = None
    cross_account_retrieval_count: int = Field(ge=0)
    retrievals_with_usable_context: int = Field(ge=0)
    cross_account_consumed_by_agent_count: int = Field(ge=0)


class EvaluationCoverageReport(BaseModel):
    """Explicit reporting of partial agent coverage and unevaluable scenarios."""

    model_config = ConfigDict(extra="forbid")

    partial_coverage: bool
    coverage_status: Literal["partial_coverage", "full_coverage"]
    available_agents: list[str]
    unavailable_agents: list[str]
    supported_event_count: int = Field(ge=0)
    unsupported_event_count: int = Field(ge=0)
    unevaluable_scenarios: list[dict[str, str]] = Field(default_factory=list)


class SingleRunEvaluation(BaseModel):
    """Complete evaluation of one replayed benchmark run against isolated ground truth."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    mode: BenchmarkMode
    classification: ClassificationMetrics
    scenario_metrics: ScenarioTimingMetrics
    memory_metrics: MemoryEvaluationMetrics
    coverage: EvaluationCoverageReport
    monitoring_only_signal_count: int = Field(ge=0)
    actionable_signal_count: int = Field(ge=0)


class MetricDelta(BaseModel):
    """Neutral A/B comparison delta for a single metric."""

    model_config = ConfigDict(extra="forbid")

    metric_name: str
    no_memory_value: float | int | None = None
    shared_memory_value: float | int | None = None
    absolute_difference: float | None = None
    relative_percent_difference: float | None = None
    status: Literal["improved", "unchanged", "regressed", "not_comparable"]
    higher_is_better: bool | None = None


class EvaluationReportPayload(BaseModel):
    """Complete machine-readable JSON evaluation report for a paired A/B experiment."""

    model_config = ConfigDict(extra="forbid")

    report_id: str
    experiment_id: str
    dataset_id: str
    dataset_sha256: str
    generated_at: UTCDatetime
    evaluation_version: str
    evaluation_methodology: dict[str, Any]
    coverage_status: str
    ground_truth_integrity_status: str
    no_memory_evaluation: SingleRunEvaluation
    shared_memory_evaluation: SingleRunEvaluation
    comparison_results: list[MetricDelta]
    known_limitations: list[str]
