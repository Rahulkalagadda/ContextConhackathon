"""JSON, CSV, and Markdown benchmark evaluation report generator."""

from __future__ import annotations

import csv
import io
import json
import os
import re
import tempfile
from pathlib import Path

from app.evaluation.models import EvaluationReportPayload

_SAFE_REPORT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _validate_safe_report_path(reports_dir: Path, report_id: str, ext: str) -> Path:
    if not _SAFE_REPORT_ID_RE.match(report_id):
        raise ValueError(f"Invalid report_id '{report_id}' for report export.")
    root = reports_dir.resolve()
    target = (root / f"{report_id}.{ext}").resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Report output path escapes configured reports directory.") from exc
    return target


def _atomic_write_new(target: Path, content: str, *, allow_overwrite: bool = False) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not allow_overwrite:
        raise FileExistsError(f"Report artifact already exists: {target.name}")
    fd, tmp_name = tempfile.mkstemp(
        dir=str(target.parent),
        prefix=f".{target.name}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def render_report_json(report: EvaluationReportPayload) -> str:
    """Serialize EvaluationReportPayload as canonical pretty JSON."""
    return json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"


def render_report_csv(report: EvaluationReportPayload) -> str:
    """Render neutral A/B comparison deltas as machine-readable CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "metric_name",
            "no_memory_value",
            "shared_memory_value",
            "absolute_difference",
            "relative_percent_difference",
            "status",
        ]
    )
    for delta in report.comparison_results:
        writer.writerow(
            [
                delta.metric_name,
                "" if delta.no_memory_value is None else delta.no_memory_value,
                "" if delta.shared_memory_value is None else delta.shared_memory_value,
                "" if delta.absolute_difference is None else delta.absolute_difference,
                (
                    ""
                    if delta.relative_percent_difference is None
                    else delta.relative_percent_difference
                ),
                delta.status,
            ]
        )
    return buf.getvalue()


def _fmt(val: float | int | None) -> str:
    return "N/A (null)" if val is None else str(val)


def render_report_markdown(report: EvaluationReportPayload) -> str:
    """Render comprehensive 13-section Markdown evaluation report."""
    nm = report.no_memory_evaluation
    sm = report.shared_memory_evaluation
    nm_cm = nm.classification.confusion_matrix
    sm_cm = sm.classification.confusion_matrix

    lines = [
        f"# TrailGuard A/B Evaluation Report — `{report.report_id}`",
        "",
        "## 1. Executive Summary",
        f"- **Experiment ID:** `{report.experiment_id}`",
        f"- **Dataset:** `{report.dataset_id}` (`sha256: {report.dataset_sha256}`)",
        f"- **Evaluation Version:** `{report.evaluation_version}`",
        f"- **Coverage Status:** `{report.coverage_status}`",
        f"- **Ground-Truth Integrity:** `{report.ground_truth_integrity_status}`",
        "",
        "## 2. Experiment Configuration",
        f"- `min_alert_severity`: `{report.evaluation_methodology['min_alert_severity']}`",
        f"- `allow_action_excluded`: `{report.evaluation_methodology['allow_action_excluded']}`",
        f"- `no_memory` Run ID: `{nm.run_id}`",
        f"- `shared_memory` Run ID: `{sm.run_id}`",
        "",
        "## 3. Dataset Description",
        f"- Supported Events Evaluated: `{nm_cm.supported_events}`",
        f"- Unsupported Events Excluded: `{nm_cm.unsupported_events}`",
        f"- Total Attack Scenarios: `{nm.scenario_metrics.total_attack_scenarios}` "
        f"(Evaluable: `{nm.scenario_metrics.evaluable_attack_scenarios}`)",
        "",
        "## 4. Evaluation Methodology",
        f"- Event-level unit: `{report.evaluation_methodology['event_level_unit']}`",
        f"- Scenario-level unit: `{report.evaluation_methodology['scenario_level_unit']}`",
        f"- Takeover point rule: `{report.evaluation_methodology['takeover_point_rule']}`",
        "",
        "## 5. No-Memory Results",
        f"- Precision: `{_fmt(nm.classification.precision)}`",
        f"- Recall: `{_fmt(nm.classification.recall)}`",
        f"- False Positive Rate: `{_fmt(nm.classification.false_positive_rate)}`",
        f"- Attack Detection Rate: `{_fmt(nm.scenario_metrics.attack_detection_rate)}`",
        f"- Pre-Takeover Detection Rate: `{_fmt(nm.scenario_metrics.pre_takeover_detection_rate)}`",
        "",
        "## 6. Shared-Memory Results",
        f"- Precision: `{_fmt(sm.classification.precision)}`",
        f"- Recall: `{_fmt(sm.classification.recall)}`",
        f"- False Positive Rate: `{_fmt(sm.classification.false_positive_rate)}`",
        f"- Attack Detection Rate: `{_fmt(sm.scenario_metrics.attack_detection_rate)}`",
        f"- Pre-Takeover Detection Rate: `{_fmt(sm.scenario_metrics.pre_takeover_detection_rate)}`",
        "",
        "## 7. A/B Comparison",
        "| Metric | no_memory | shared_memory | Abs Diff | Rel % | Status |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for d in report.comparison_results:
        row_prefix = (
            f"| `{d.metric_name}` | {_fmt(d.no_memory_value)} | "
            f"{_fmt(d.shared_memory_value)} |"
        )
        lines.append(
            f"{row_prefix} {_fmt(d.absolute_difference)} | "
            f"{_fmt(d.relative_percent_difference)} | `{d.status}` |"
        )

    lines.extend(
        [
            "",
            "## 8. Confusion Matrices (Event-Level)",
            f"- **no_memory:** TP={nm_cm.tp}, FP={nm_cm.fp}, TN={nm_cm.tn}, FN={nm_cm.fn} "
            f"(Excluded: {nm_cm.excluded_targets})",
            f"- **shared_memory:** TP={sm_cm.tp}, FP={sm_cm.fp}, TN={sm_cm.tn}, FN={sm_cm.fn} "
            f"(Excluded: {sm_cm.excluded_targets})",
            "",
            "## 9. Detection Timing",
            f"- `no_memory` Early Steps (Mean / Median): "
            f"{_fmt(nm.scenario_metrics.early_detection_steps_mean)} / "
            f"{_fmt(nm.scenario_metrics.early_detection_steps_median)}",
            f"- `shared_memory` Early Steps (Mean / Median): "
            f"{_fmt(sm.scenario_metrics.early_detection_steps_mean)} / "
            f"{_fmt(sm.scenario_metrics.early_detection_steps_median)}",
            f"- `no_memory` Event-Time Latency Mean (s): "
            f"{_fmt(nm.scenario_metrics.detection_latency_seconds_mean)}",
            f"- `shared_memory` Event-Time Latency Mean (s): "
            f"{_fmt(sm.scenario_metrics.detection_latency_seconds_mean)}",
            f"- Processing Latency Status: `{sm.scenario_metrics.processing_latency_status}`",
            "",
            "## 10. Memory Retrieval Analysis",
            f"- `shared_memory` Queries: `{sm.memory_metrics.total_retrieval_queries}`, "
            f"Hits with Records: `{sm.memory_metrics.queries_with_records}` "
            f"(Rate: `{_fmt(sm.memory_metrics.retrieval_success_rate)}`)",
            f"- Retrievals with Usable Agent Context: "
            f"`{sm.memory_metrics.retrievals_with_usable_context}`",
            f"- Cross-Account Retrievals Logged: "
            f"`{sm.memory_metrics.cross_account_retrieval_count}` "
            f"(Consumed by Agent: `{sm.memory_metrics.cross_account_consumed_by_agent_count}`)",
            "",
            "## 11. Agent Coverage",
            f"- Available Agents: `{', '.join(nm.coverage.available_agents)}`",
            f"- Unavailable Agents: `{', '.join(nm.coverage.unavailable_agents)}`",
            f"- Unevaluable Attack Scenarios: `{len(nm.coverage.unevaluable_scenarios)}`",
            "",
            "## 12. Limitations",
        ]
    )
    for lim in report.known_limitations:
        lines.append(f"- {lim}")

    lines.extend(
        [
            "",
            "## 13. Conclusion",
            "Results reflect deterministic replay under the observed agent coverage and "
            "synthetic ground truth without exaggeration or manual score adjustments.",
            "",
        ]
    )
    return "\n".join(lines)


def write_report_artifacts(
    report: EvaluationReportPayload,
    reports_dir: Path,
    *,
    allow_overwrite: bool = False,
) -> dict[str, str]:
    """Write JSON, CSV, and Markdown report files atomically under `reports_dir`."""
    json_path = _validate_safe_report_path(reports_dir, report.report_id, "json")
    csv_path = _validate_safe_report_path(reports_dir, report.report_id, "csv")
    md_path = _validate_safe_report_path(reports_dir, report.report_id, "md")

    _atomic_write_new(json_path, render_report_json(report), allow_overwrite=allow_overwrite)
    _atomic_write_new(csv_path, render_report_csv(report), allow_overwrite=allow_overwrite)
    _atomic_write_new(md_path, render_report_markdown(report), allow_overwrite=allow_overwrite)

    return {
        "json": json_path.name,
        "csv": csv_path.name,
        "markdown": md_path.name,
    }
