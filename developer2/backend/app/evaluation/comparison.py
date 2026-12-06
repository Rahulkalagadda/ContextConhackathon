"""Neutral paired A/B metric comparison logic."""

from __future__ import annotations

from typing import Literal

from app.evaluation.models import MetricDelta, SingleRunEvaluation


def _compare_metric(
    metric_name: str,
    no_mem_val: float | int | None,
    shared_val: float | int | None,
    *,
    higher_is_better: bool | None,
) -> MetricDelta:
    if no_mem_val is None or shared_val is None:
        return MetricDelta(
            metric_name=metric_name,
            no_memory_value=no_mem_val,
            shared_memory_value=shared_val,
            absolute_difference=None,
            relative_percent_difference=None,
            status="not_comparable",
            higher_is_better=higher_is_better,
        )

    abs_diff = round(float(shared_val) - float(no_mem_val), 6)
    rel_pct: float | None = None
    if float(no_mem_val) != 0.0:
        rel_pct = round((abs_diff / float(no_mem_val)) * 100.0, 4)

    status: Literal["improved", "unchanged", "regressed", "not_comparable"]
    if abs_diff == 0.0:
        status = "unchanged"
    elif higher_is_better is None:
        status = "not_comparable"
    elif higher_is_better:
        status = "improved" if abs_diff > 0.0 else "regressed"
    else:
        status = "improved" if abs_diff < 0.0 else "regressed"

    return MetricDelta(
        metric_name=metric_name,
        no_memory_value=no_mem_val,
        shared_memory_value=shared_val,
        absolute_difference=abs_diff,
        relative_percent_difference=rel_pct,
        status=status,
        higher_is_better=higher_is_better,
    )


def compare_evaluations(
    no_memory_eval: SingleRunEvaluation,
    shared_memory_eval: SingleRunEvaluation,
) -> list[MetricDelta]:
    """Compute neutral A/B comparison deltas across classification, timing, and memory."""
    nm_cls = no_memory_eval.classification
    sm_cls = shared_memory_eval.classification
    nm_scn = no_memory_eval.scenario_metrics
    sm_scn = shared_memory_eval.scenario_metrics
    nm_mem = no_memory_eval.memory_metrics
    sm_mem = shared_memory_eval.memory_metrics

    specs: list[tuple[str, float | int | None, float | int | None, bool | None]] = [
        ("precision", nm_cls.precision, sm_cls.precision, True),
        ("recall", nm_cls.recall, sm_cls.recall, True),
        ("false_positive_rate", nm_cls.false_positive_rate, sm_cls.false_positive_rate, False),
        ("attack_detection_rate", nm_scn.attack_detection_rate, sm_scn.attack_detection_rate, True),
        (
            "pre_takeover_detection_rate",
            nm_scn.pre_takeover_detection_rate,
            sm_scn.pre_takeover_detection_rate,
            True,
        ),
        (
            "early_detection_steps_mean",
            nm_scn.early_detection_steps_mean,
            sm_scn.early_detection_steps_mean,
            True,
        ),
        (
            "detection_latency_seconds_mean",
            nm_scn.detection_latency_seconds_mean,
            sm_scn.detection_latency_seconds_mean,
            False,
        ),
        (
            "retrieval_success_rate",
            nm_mem.retrieval_success_rate,
            sm_mem.retrieval_success_rate,
            True,
        ),
        (
            "retrievals_with_usable_context",
            nm_mem.retrievals_with_usable_context,
            sm_mem.retrievals_with_usable_context,
            True,
        ),
        ("true_positives", nm_cls.confusion_matrix.tp, sm_cls.confusion_matrix.tp, True),
        ("false_positives", nm_cls.confusion_matrix.fp, sm_cls.confusion_matrix.fp, False),
        ("false_negatives", nm_cls.confusion_matrix.fn, sm_cls.confusion_matrix.fn, False),
        ("true_negatives", nm_cls.confusion_matrix.tn, sm_cls.confusion_matrix.tn, True),
        (
            "actionable_signal_count",
            no_memory_eval.actionable_signal_count,
            shared_memory_eval.actionable_signal_count,
            None,
        ),
    ]

    return [
        _compare_metric(name, nm_val, sm_val, higher_is_better=hib)
        for name, nm_val, sm_val, hib in specs
    ]
