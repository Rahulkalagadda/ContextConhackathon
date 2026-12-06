"""Evaluation-only ground-truth loader and integrity checker.

CRITICAL ISOLATION INVARIANT:
This module belongs strictly to `app/evaluation/` and must NEVER be imported
by `app/agents/`, `app/benchmark/`, or runtime event/investigation services.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from app.benchmark.results import ReplayTraceRecord
from app.generation.ground_truth import GroundTruthDataset, load_ground_truth


class GroundTruthIntegrityError(Exception):
    """Raised when evaluation ground truth is missing, corrupt, or inconsistent."""


def load_evaluation_ground_truth(
    *,
    fixtures_dir: Path,
    dataset_id: str,
    traces: Sequence[ReplayTraceRecord] = (),
) -> GroundTruthDataset:
    """Load and validate evaluation-only ground truth for `dataset_id` without modifying it."""
    gt_path = (fixtures_dir.resolve() / dataset_id / "ground_truth" / "ground_truth.json").resolve()
    try:
        gt_path.relative_to(fixtures_dir.resolve())
    except ValueError as exc:
        raise GroundTruthIntegrityError("Ground-truth path escapes fixtures root.") from exc

    if not gt_path.is_file():
        raise GroundTruthIntegrityError(
            f"Evaluation ground truth file not found for dataset '{dataset_id}'."
        )

    try:
        gt = load_ground_truth(gt_path)
    except (json.JSONDecodeError, ValidationError, ValueError, OSError) as exc:
        raise GroundTruthIntegrityError(
            f"Corrupt or invalid ground_truth.json for dataset '{dataset_id}': {exc}"
        ) from exc

    if traces:
        trace_event_ids = {t.event_id for t in traces}
        missing_events = [
            eid
            for scn in gt.scenarios
            for eid in scn.event_ids
            if eid not in trace_event_ids
        ]
        if missing_events:
            raise GroundTruthIntegrityError(
                f"Ground truth references {len(missing_events)} event_id(s) absent from traces."
            )

    return gt
