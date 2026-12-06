"""Deterministic mapping from raw ReplayTraceRecord signals to binary predictions."""

from __future__ import annotations

from dataclasses import dataclass

from app.benchmark.results import ReplayTraceRecord
from app.schemas.contracts import RecommendedAction, SignalContract, SignalSeverity

_SEVERITY_RANK: dict[str, int] = {
    str(SignalSeverity.LOW): 1,
    str(SignalSeverity.MEDIUM): 2,
    str(SignalSeverity.HIGH): 3,
    str(SignalSeverity.CRITICAL): 4,
}


@dataclass(frozen=True)
class EventPrediction:
    """Evaluated binary prediction for a single replayed EventContract."""

    event_id: str
    sequence_index: int
    is_evaluable: bool
    exclusion_reason: str | None
    is_positive: bool
    eligible_signals: list[SignalContract]
    monitoring_signals: list[SignalContract]


def is_eligible_detection_signal(
    signal: SignalContract,
    *,
    min_alert_severity: SignalSeverity = SignalSeverity.MEDIUM,
) -> bool:
    """Return True iff signal meets severity threshold and is not an explicit `allow`."""
    if str(signal.recommended_action) == str(RecommendedAction.ALLOW):
        return False
    return _SEVERITY_RANK.get(str(signal.severity), 0) >= _SEVERITY_RANK[str(min_alert_severity)]


def map_trace_to_prediction(
    trace: ReplayTraceRecord,
    *,
    min_alert_severity: SignalSeverity = SignalSeverity.MEDIUM,
) -> EventPrediction:
    """Convert one ReplayTraceRecord into an event-level binary prediction without inflation."""
    if trace.execution_status != "executed":
        return EventPrediction(
            event_id=trace.event_id,
            sequence_index=trace.sequence_index,
            is_evaluable=False,
            exclusion_reason=trace.execution_status,
            is_positive=False,
            eligible_signals=[],
            monitoring_signals=[],
        )

    eligible: list[SignalContract] = []
    monitoring: list[SignalContract] = []
    for sig in trace.signals:
        if is_eligible_detection_signal(sig, min_alert_severity=min_alert_severity):
            eligible.append(sig)
        else:
            monitoring.append(sig)

    return EventPrediction(
        event_id=trace.event_id,
        sequence_index=trace.sequence_index,
        is_evaluable=True,
        exclusion_reason=None,
        is_positive=len(eligible) > 0,
        eligible_signals=eligible,
        monitoring_signals=monitoring,
    )
