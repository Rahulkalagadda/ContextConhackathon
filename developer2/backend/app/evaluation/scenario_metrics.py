"""Scenario-level attack detection, pre-takeover timing, and latency metrics."""

from __future__ import annotations

from collections.abc import Sequence
from statistics import mean, median

from app.benchmark.results import ReplayTraceRecord
from app.evaluation.metrics import safe_divide
from app.evaluation.models import ScenarioTimingMetrics
from app.evaluation.prediction_mapper import EventPrediction
from app.generation.ground_truth import GroundTruthScenarioRecord


def _resolve_takeover_event_id(
    scn: GroundTruthScenarioRecord,
    ordered_malicious_ids: list[str],
) -> tuple[str | None, str | None]:
    """Identify the unambiguous takeover event ID, or return `(None, reason)`."""
    if scn.expected_outcome == "pre_loss_probe_detected":
        return None, "no_takeover_point_pre_loss_probe"
    if "ambiguous" in scn.expected_outcome.lower():
        return None, "ambiguous_takeover_point"
    if len(ordered_malicious_ids) < 2:
        return None, "insufficient_multi_step_malicious_events"
    return ordered_malicious_ids[-1], None


def compute_scenario_timing_metrics(
    scenarios: Sequence[GroundTruthScenarioRecord],
    traces: Sequence[ReplayTraceRecord],
    predictions_by_event_id: dict[str, EventPrediction],
) -> tuple[ScenarioTimingMetrics, list[dict[str, str]]]:
    """Evaluate scenario attack detection rate, pre-takeover rate, early steps, and latency."""
    trace_by_id = {t.event_id: t for t in traces}

    attack_scenarios = [s for s in scenarios if s.is_attack]
    evaluable_attacks = 0
    unevaluable_scenarios: list[dict[str, str]] = []
    detected_attacks = 0

    takeover_evaluable = 0
    unevaluable_takeover = 0
    pre_takeover_detected = 0

    early_steps_samples: list[int] = []
    latency_samples: list[float] = []

    for scn in attack_scenarios:
        ordered_scn_traces = sorted(
            (trace_by_id[eid] for eid in scn.event_ids if eid in trace_by_id),
            key=lambda t: (t.sequence_index, t.event_timestamp, t.event_id),
        )
        scn_pos_by_eid = {t.event_id: idx for idx, t in enumerate(ordered_scn_traces)}

        evaluable_scn_traces = [
            t
            for t in ordered_scn_traces
            if predictions_by_event_id.get(t.event_id) is not None
            and predictions_by_event_id[t.event_id].is_evaluable
        ]

        if not evaluable_scn_traces:
            unevaluable_scenarios.append(
                {
                    "scenario_id": scn.scenario_id,
                    "scenario_type": scn.scenario_type,
                    "reason": "no_supported_agent_events",
                }
            )
            continue

        evaluable_attacks += 1
        malicious_set = set(scn.malicious_event_ids)
        ordered_malicious_traces = [t for t in ordered_scn_traces if t.event_id in malicious_set]
        ordered_malicious_ids = [t.event_id for t in ordered_malicious_traces]

        detected_malicious_traces = [
            t
            for t in ordered_malicious_traces
            if predictions_by_event_id[t.event_id].is_evaluable
            and predictions_by_event_id[t.event_id].is_positive
        ]

        if detected_malicious_traces:
            detected_attacks += 1
            first_det = detected_malicious_traces[0]
            if scn.attack_start_timestamp is not None:
                delta_sec = round(
                    (first_det.event_timestamp - scn.attack_start_timestamp).total_seconds(),
                    3,
                )
                latency_samples.append(delta_sec)

        takeover_eid, _takeover_reason = _resolve_takeover_event_id(scn, ordered_malicious_ids)
        if takeover_eid is None:
            unevaluable_takeover += 1
            continue

        takeover_evaluable += 1
        if detected_malicious_traces:
            first_det = detected_malicious_traces[0]
            first_idx = scn_pos_by_eid[first_det.event_id]
            takeover_idx = scn_pos_by_eid[takeover_eid]
            if first_idx < takeover_idx:
                pre_takeover_detected += 1
                early_steps_samples.append(takeover_idx - first_idx)
            elif first_idx == takeover_idx:
                early_steps_samples.append(0)
            # Detection strictly after takeover does not count as early or pre-takeover.

    metrics = ScenarioTimingMetrics(
        total_attack_scenarios=len(attack_scenarios),
        evaluable_attack_scenarios=evaluable_attacks,
        unevaluable_attack_scenarios=len(unevaluable_scenarios),
        detected_attack_scenarios=detected_attacks,
        attack_detection_rate=safe_divide(detected_attacks, evaluable_attacks),
        takeover_evaluable_scenarios=takeover_evaluable,
        unevaluable_takeover_scenarios=unevaluable_takeover,
        pre_takeover_detected_scenarios=pre_takeover_detected,
        pre_takeover_detection_rate=safe_divide(pre_takeover_detected, takeover_evaluable),
        early_detection_steps_mean=(
            round(mean(early_steps_samples), 4) if early_steps_samples else None
        ),
        early_detection_steps_median=(
            round(float(median(early_steps_samples)), 4) if early_steps_samples else None
        ),
        early_detection_samples=len(early_steps_samples),
        detection_latency_seconds_mean=(
            round(mean(latency_samples), 3) if latency_samples else None
        ),
        detection_latency_seconds_median=(
            round(float(median(latency_samples)), 3) if latency_samples else None
        ),
        earliest_detection_seconds=min(latency_samples) if latency_samples else None,
        latest_detection_seconds=max(latency_samples) if latency_samples else None,
        processing_latency_status="unavailable_event_timestamps_only",
    )
    return metrics, unevaluable_scenarios
