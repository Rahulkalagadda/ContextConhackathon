"""Event-level binary classification metrics and confusion matrix."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from app.evaluation.models import ClassificationMetrics, ConfusionMatrix
from app.evaluation.prediction_mapper import EventPrediction


def safe_divide(numerator: int | float, denominator: int | float) -> float | None:
    """Return rounded ratio, or `None` when denominator is zero (never fabricate 0.0)."""
    if denominator == 0:
        return None
    return round(float(numerator) / float(denominator), 6)


def compute_classification_metrics(
    predictions: Sequence[EventPrediction],
    malicious_event_ids: set[str],
) -> ClassificationMetrics:
    """Compute event-level TP/FP/TN/FN, precision, recall, and FPR excluding unsupported events."""
    tp = 0
    fp = 0
    tn = 0
    fn = 0
    excluded = 0
    exclusion_reasons: Counter[str] = Counter()
    supported_events = 0
    unsupported_events = 0

    for pred in predictions:
        if not pred.is_evaluable:
            excluded += 1
            reason = pred.exclusion_reason or "excluded"
            exclusion_reasons[reason] += 1
            if reason == "unsupported_agent_missing":
                unsupported_events += 1
            continue

        supported_events += 1
        is_actual_malicious = pred.event_id in malicious_event_ids
        if pred.is_positive and is_actual_malicious:
            tp += 1
        elif pred.is_positive and not is_actual_malicious:
            fp += 1
        elif not pred.is_positive and is_actual_malicious:
            fn += 1
        else:
            tn += 1

    matrix = ConfusionMatrix(
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        evaluated_targets=tp + fp + tn + fn,
        excluded_targets=excluded,
        exclusion_reasons=dict(sorted(exclusion_reasons.items())),
        supported_events=supported_events,
        unsupported_events=unsupported_events,
    )
    return ClassificationMetrics(
        precision=safe_divide(tp, tp + fp),
        recall=safe_divide(tp, tp + fn),
        false_positive_rate=safe_divide(fp, fp + tn),
        confusion_matrix=matrix,
    )
