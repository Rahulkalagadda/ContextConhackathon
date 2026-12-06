"""Controlled, ground-truth-isolated dataset loader for benchmark replay.

CRITICAL ISOLATION INVARIANT:
This module must NEVER read, open, or import `ground_truth/ground_truth.json`.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.contracts import EventContract
from app.schemas.schema_validator import validate_against_contract_schema

_SAFE_DATASET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_FORBIDDEN_EVENT_KEYS = frozenset(
    {
        "is_fraud",
        "is_attack",
        "attack_type",
        "attack_family",
        "malicious_event_ids",
        "expected_outcome",
        "ground_truth",
        "campaign_role",
    }
)


class DatasetAccessError(Exception):
    """Raised when a requested dataset ID is invalid, outside fixtures root, or missing."""


class DatasetIntegrityError(Exception):
    """Raised when dataset JSONL, contracts, ordering, or SHA-256 manifest fails validation."""


class DatasetCatalogEntry(BaseModel):
    """Safe metadata about an available dataset under the fixtures root."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    manifest_id: str | None = None
    event_count: int = Field(ge=0)
    events_sha256: str


class LoadedDataset(BaseModel):
    """Validated event stream ready for deterministic benchmark replay."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    manifest_id: str | None = None
    events_sha256: str
    event_count: int = Field(ge=0)
    account_count: int = Field(ge=0)
    ordering_policy: str = "preserve_jsonl_chronological"
    events: list[EventContract]


def _resolve_dataset_dir(fixtures_root: Path, dataset_id: str) -> Path:
    if not _SAFE_DATASET_ID_RE.match(dataset_id):
        raise DatasetAccessError(
            f"Invalid dataset_id '{dataset_id}'. Only alphanumeric, '-', and '_' are permitted."
        )
    root_resolved = fixtures_root.resolve()
    candidate = (root_resolved / dataset_id).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError as exc:
        raise DatasetAccessError("Dataset path escapes permitted fixtures root.") from exc
    if not candidate.is_dir():
        raise DatasetAccessError(f"Dataset '{dataset_id}' not found in fixtures directory.")
    return candidate


def list_available_datasets(fixtures_root: Path) -> list[DatasetCatalogEntry]:
    """Enumerate valid dataset directories inside `fixtures_root` without touching ground truth."""
    if not fixtures_root.is_dir():
        return []
    entries: list[DatasetCatalogEntry] = []
    for child in sorted(fixtures_root.iterdir(), key=lambda p: p.name):
        if not child.is_dir() or not _SAFE_DATASET_ID_RE.match(child.name):
            continue
        events_path = child / "events.jsonl"
        if not events_path.is_file():
            continue
        raw_bytes = events_path.read_bytes()
        sha = hashlib.sha256(raw_bytes).hexdigest()
        line_count = sum(1 for ln in raw_bytes.decode("utf-8").splitlines() if ln.strip())
        manifest_id: str | None = None
        manifest_path = child / "dataset_manifest.json"
        if manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest_id = manifest.get("dataset_id")
        entries.append(
            DatasetCatalogEntry(
                dataset_id=child.name,
                manifest_id=manifest_id,
                event_count=line_count,
                events_sha256=sha,
            )
        )
    return entries


def _check_no_forbidden_keys(raw_obj: dict[str, Any], line_no: int) -> None:
    for key in raw_obj:
        if key in _FORBIDDEN_EVENT_KEYS:
            raise DatasetIntegrityError(
                f"Line {line_no}: event payload contains forbidden ground-truth key '{key}'."
            )
    attrs = raw_obj.get("attributes")
    if isinstance(attrs, dict):
        for key in attrs:
            if key in _FORBIDDEN_EVENT_KEYS:
                raise DatasetIntegrityError(
                    f"Line {line_no}: event attributes contain forbidden key '{key}'."
                )


def load_dataset(fixtures_root: Path, dataset_id: str) -> LoadedDataset:
    """Load, validate, and verify integrity of a dataset inside `fixtures_root`."""
    dataset_dir = _resolve_dataset_dir(fixtures_root, dataset_id)
    events_path = dataset_dir / "events.jsonl"
    if not events_path.is_file():
        raise DatasetAccessError(f"Dataset '{dataset_id}' is missing events.jsonl.")

    raw_bytes = events_path.read_bytes()
    events_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    manifest_id: str | None = None
    manifest_path = dataset_dir / "dataset_manifest.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise DatasetIntegrityError(f"Malformed dataset_manifest.json: {exc}") from exc
        manifest_id = manifest.get("dataset_id")
        expected_hashes = manifest.get("artifact_sha256")
        if isinstance(expected_hashes, dict) and "events.jsonl" in expected_hashes:
            if expected_hashes["events.jsonl"] != events_sha256:
                raise DatasetIntegrityError(
                    "events.jsonl SHA-256 mismatch against dataset_manifest.json."
                )

    lines = raw_bytes.decode("utf-8").splitlines()
    events: list[EventContract] = []
    seen_event_ids: set[str] = set()

    for idx, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            raw_obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise DatasetIntegrityError(f"Malformed JSON on line {idx}: {exc}") from exc
        if not isinstance(raw_obj, dict):
            raise DatasetIntegrityError(f"Line {idx}: expected JSON object.")

        _check_no_forbidden_keys(raw_obj, idx)

        try:
            evt = EventContract.model_validate(raw_obj)
            validate_against_contract_schema("event", evt.model_dump(mode="json"))
        except Exception as exc:
            raise DatasetIntegrityError(
                f"Line {idx}: event failed contract validation: {exc}"
            ) from exc

        if evt.event_id in seen_event_ids:
            raise DatasetIntegrityError(f"Line {idx}: duplicate event_id '{evt.event_id}'.")
        seen_event_ids.add(evt.event_id)

        if events:
            prev = events[-1]
            if (evt.event_timestamp, evt.event_id) < (prev.event_timestamp, prev.event_id):
                raise DatasetIntegrityError(
                    f"Line {idx}: chronological ordering violation "
                    f"({evt.event_id} precedes {prev.event_id})."
                )

        events.append(evt)

    if manifest_path.is_file():
        expected_count = manifest.get("event_count")
        if isinstance(expected_count, int) and expected_count != len(events):
            raise DatasetIntegrityError(
                f"Event count mismatch: manifest specifies {expected_count}, found {len(events)}."
            )

    return LoadedDataset(
        dataset_id=dataset_id,
        manifest_id=manifest_id,
        events_sha256=events_sha256,
        event_count=len(events),
        account_count=len({e.account_id for e in events}),
        events=events,
    )
