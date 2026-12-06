"""Core Phase 7 evaluation engine joining replay traces with isolated ground truth."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from app.benchmark.agent_executor import AgentCoverageSummary
from app.benchmark.results import ReplayTraceRecord
from app.evaluation.comparison import compare_evaluations
from app.evaluation.config import EVALUATION_VERSION, EvaluationConfig
from app.evaluation.coverage import build_coverage_report
from app.evaluation.memory_metrics import compute_memory_metrics
from app.evaluation.metrics import compute_classification_metrics
from app.evaluation.models import EvaluationReportPayload, SingleRunEvaluation
from app.evaluation.prediction_mapper import map_trace_to_prediction
from app.evaluation.scenario_metrics import compute_scenario_timing_metrics
from app.generation.ground_truth import GroundTruthDataset
from app.schemas.contracts import BenchmarkMode


def evaluate_single_run(
    *,
    run_id: str,
    mode: BenchmarkMode,
    traces: Sequence[ReplayTraceRecord],
    ground_truth: GroundTruthDataset,
    agent_coverage: AgentCoverageSummary,
    config: EvaluationConfig | None = None,
) -> SingleRunEvaluation:
    """Evaluate one replayed run against isolated ground truth."""
    cfg = config or EvaluationConfig()
    malicious_ids = ground_truth.malicious_event_id_set()

    predictions = [
        map_trace_to_prediction(trace, min_alert_severity=cfg.min_alert_severity)
        for trace in traces
    ]
    pred_by_event = {p.event_id: p for p in predictions}

    classification = compute_classification_metrics(predictions, malicious_ids)
    scenario_metrics, unevaluable_scenarios = compute_scenario_timing_metrics(
        ground_truth.scenarios,
        traces,
        pred_by_event,
    )
    memory_metrics = compute_memory_metrics(traces)
    coverage = build_coverage_report(
        agent_coverage,
        classification.confusion_matrix,
        unevaluable_scenarios,
    )

    actionable_signal_count = sum(len(p.eligible_signals) for p in predictions)
    monitoring_only_signal_count = sum(len(p.monitoring_signals) for p in predictions)

    return SingleRunEvaluation(
        run_id=run_id,
        mode=mode,
        classification=classification,
        scenario_metrics=scenario_metrics,
        memory_metrics=memory_metrics,
        coverage=coverage,
        monitoring_only_signal_count=monitoring_only_signal_count,
        actionable_signal_count=actionable_signal_count,
    )


def evaluate_paired_experiment(
    *,
    report_id: str,
    experiment_id: str,
    dataset_id: str,
    dataset_sha256: str,
    run_a_id: str,
    traces_a: Sequence[ReplayTraceRecord],
    run_b_id: str,
    traces_b: Sequence[ReplayTraceRecord],
    ground_truth: GroundTruthDataset,
    agent_coverage: AgentCoverageSummary,
    config: EvaluationConfig | None = None,
    generated_at: datetime | None = None,
) -> EvaluationReportPayload:
    """Evaluate both runs of a paired A/B experiment using identical rules and ground truth."""
    cfg = config or EvaluationConfig()
    eval_no_mem = evaluate_single_run(
        run_id=run_a_id,
        mode=BenchmarkMode.NO_MEMORY,
        traces=traces_a,
        ground_truth=ground_truth,
        agent_coverage=agent_coverage,
        config=cfg,
    )
    eval_shared = evaluate_single_run(
        run_id=run_b_id,
        mode=BenchmarkMode.SHARED_MEMORY,
        traces=traces_b,
        ground_truth=ground_truth,
        agent_coverage=agent_coverage,
        config=cfg,
    )
    deltas = compare_evaluations(eval_no_mem, eval_shared)

    limitations = [
        (
            "Partial agent coverage: only transaction_agent and support_agent executed "
            f"(unavailable: {', '.join(agent_coverage.unavailable_agents)})."
            if agent_coverage.partial_coverage
            else "Full 4-agent coverage executed."
        ),
        (
            "Cross-account memory boundary: InMemoryExperimentAdapter retrieves grounded "
            "cross-account matches and logs them in retrieval audit metadata, but existing "
            "TransactionAgent filters prior_suspicious_signals by matching account_id and "
            "SupportAgent does not consume prior_suspicious_signals."
        ),
        (
            "Processing latency is unavailable from event-timestamp traces; reported latency "
            "reflects event-time delta from attack_start_timestamp to first detection."
        ),
        (
            "Evaluation uses synthetic dataset scenarios and does not claim production "
            "banking-grade fraud accuracy."
        ),
    ]

    methodology = {
        "event_level_unit": "executed_event_binary_classification",
        "scenario_level_unit": "scenario_binary_detection_and_takeover_timing",
        "min_alert_severity": str(cfg.min_alert_severity),
        "allow_action_excluded": True,
        "unsupported_events_excluded_from_tn_fn": True,
        "deduplicated_per_event_prediction": True,
        "takeover_point_rule": "final_chronological_malicious_event_min_2_steps",
    }

    ts = (generated_at or datetime.now(UTC)).astimezone(UTC)
    return EvaluationReportPayload(
        report_id=report_id,
        experiment_id=experiment_id,
        dataset_id=dataset_id,
        dataset_sha256=dataset_sha256,
        generated_at=ts,
        evaluation_version=EVALUATION_VERSION,
        evaluation_methodology=methodology,
        coverage_status=eval_no_mem.coverage.coverage_status,
        ground_truth_integrity_status="verified",
        no_memory_evaluation=eval_no_mem,
        shared_memory_evaluation=eval_shared,
        comparison_results=deltas,
        known_limitations=limitations,
    )
