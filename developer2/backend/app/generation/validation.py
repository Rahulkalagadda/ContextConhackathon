"""Structural, isolation, and SHA-256 validation for generated datasets."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.generation.config import ScenarioType
from app.generation.ground_truth import (
    FORBIDDEN_EVENT_GROUND_TRUTH_KEYS,
    GroundTruthDataset,
)
from app.schemas.contracts import EventContract
from app.schemas.schema_validator import validate_against_contract_schema


class DatasetValidationReport(BaseModel):
    """Summary returned after validating all generated dataset artifacts."""

    model_config = ConfigDict(extra="forbid")

    valid: bool
    event_count: int
    scenario_count: int
    attack_scenarios: int
    legitimate_scenarios: int
    campaign_pairs_verified: int
    hashes_verified: bool
    errors: list[str]


def compute_sha256_bytes(data: bytes) -> str:
    """Return hex SHA-256 digest for exact artifact bytes."""
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    """Return hex SHA-256 digest of a file on disk."""
    return compute_sha256_bytes(path.read_bytes())


def find_forbidden_keys_in_event(event_dict: dict[str, Any]) -> list[str]:
    """Return any ground-truth-only keys present at top level or in attributes."""
    found: list[str] = []
    for key in event_dict:
        if key in FORBIDDEN_EVENT_GROUND_TRUTH_KEYS:
            found.append(key)
    attrs = event_dict.get("attributes")
    if isinstance(attrs, dict):
        for key in attrs:
            if key in FORBIDDEN_EVENT_GROUND_TRUTH_KEYS:
                found.append(f"attributes.{key}")
    return found


def validate_generated_dataset(output_dir: Path) -> DatasetValidationReport:
    """Validate events.jsonl, ground_truth.json, scenario_summary.json, and manifest."""
    errors: list[str] = []
    events_path = output_dir / "events.jsonl"
    gt_path = output_dir / "ground_truth" / "ground_truth.json"
    manifest_path = output_dir / "dataset_manifest.json"
    summary_path = output_dir / "scenario_summary.json"

    for required in (events_path, gt_path, manifest_path):
        if not required.exists():
            errors.append(f"Missing required artifact: {required}")
    if errors:
        return DatasetValidationReport(
            valid=False,
            event_count=0,
            scenario_count=0,
            attack_scenarios=0,
            legitimate_scenarios=0,
            campaign_pairs_verified=0,
            hashes_verified=False,
            errors=errors,
        )

    raw_lines = [
        line for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    events: list[EventContract] = []
    seen_event_ids: set[str] = set()
    event_map: dict[str, EventContract] = {}

    for idx, line in enumerate(raw_lines):
        parsed = json.loads(line)
        forbidden = find_forbidden_keys_in_event(parsed)
        if forbidden:
            errors.append(f"Line {idx + 1}: forbidden ground-truth key(s) {forbidden}")
        evt = EventContract.model_validate(parsed)
        validate_against_contract_schema("event", evt.model_dump(mode="json"))
        if evt.event_id in seen_event_ids:
            errors.append(f"Duplicate event_id detected: {evt.event_id}")
        seen_event_ids.add(evt.event_id)
        events.append(evt)
        event_map[evt.event_id] = evt

    # Verify deterministic chronological ordering
    sort_keys = [(e.event_timestamp, e.event_id) for e in events]
    if sort_keys != sorted(sort_keys):
        errors.append(
            "events.jsonl is not sorted deterministically by (event_timestamp, event_id)."
        )

    gt = GroundTruthDataset.model_validate(json.loads(gt_path.read_text(encoding="utf-8")))
    seen_scenario_ids: set[str] = set()
    attack_count = 0
    legit_count = 0
    campaigns: dict[str, dict[str, Any]] = {}

    for scn in gt.scenarios:
        if scn.scenario_id in seen_scenario_ids:
            errors.append(f"Duplicate scenario_id: {scn.scenario_id}")
        seen_scenario_ids.add(scn.scenario_id)

        if scn.is_attack:
            attack_count += 1
        else:
            legit_count += 1

        for eid in scn.event_ids:
            if eid not in event_map:
                errors.append(f"Scenario {scn.scenario_id} references unknown event_id {eid}")

        if scn.campaign_id:
            bucket = campaigns.setdefault(scn.campaign_id, {})
            if scn.campaign_role:
                bucket[scn.campaign_role] = scn

    campaign_pairs_verified = 0
    for camp_id, roles in campaigns.items():
        if "attack_a_seed" in roles and "attack_b_target" in roles:
            rec_a = roles["attack_a_seed"]
            rec_b = roles["attack_b_target"]
            if rec_a.account_id == rec_b.account_id:
                errors.append(f"Campaign {camp_id} reuses same account_id for Attack A & B.")
            if (
                rec_a.attack_end_timestamp is not None
                and rec_b.attack_start_timestamp is not None
                and rec_b.attack_start_timestamp <= rec_a.attack_end_timestamp
            ):
                errors.append(
                    f"Campaign {camp_id} Attack B does not follow Attack A chronologically."
                )
            campaign_pairs_verified += 1
        elif str(ScenarioType.DISTRIBUTED_CAMPAIGN_ATO) in {
            r.scenario_type for r in roles.values()
        }:
            errors.append(f"Campaign {camp_id} is missing paired attack_a_seed/attack_b_target.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for forbidden_key in FORBIDDEN_EVENT_GROUND_TRUTH_KEYS:
        if forbidden_key in manifest:
            errors.append(f"Manifest leaks ground-truth key: {forbidden_key}")

    artifact_hashes: dict[str, str] = manifest.get("artifact_sha256", {})
    hashes_verified = True
    expected_files: dict[str, Path] = {
        "events.jsonl": events_path,
        "ground_truth/ground_truth.json": gt_path,
    }
    if summary_path.exists():
        expected_files["scenario_summary.json"] = summary_path

    for rel_key, target_path in expected_files.items():
        actual_hash = compute_sha256_file(target_path)
        if artifact_hashes.get(rel_key) != actual_hash:
            hashes_verified = False
            errors.append(f"SHA-256 mismatch for {rel_key}")

    return DatasetValidationReport(
        valid=len(errors) == 0,
        event_count=len(events),
        scenario_count=len(gt.scenarios),
        attack_scenarios=attack_count,
        legitimate_scenarios=legit_count,
        campaign_pairs_verified=campaign_pairs_verified,
        hashes_verified=hashes_verified,
        errors=errors,
    )
