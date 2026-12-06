"""Orchestrator and CLI for reproducible synthetic dataset generation.

Usage (from `developer2/backend/`):
    python -m app.generation.dataset_generator --seed 42 --accounts 20 --scenarios 30 \
        --output ../fixtures/generated
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from app.generation.config import (
    ATTACK_SCENARIO_TYPES,
    GENERATOR_VERSION,
    DatasetGenerationConfig,
    ScenarioType,
)
from app.generation.event_factory import (
    advance_time,
    build_event,
    make_account_profile,
)
from app.generation.ground_truth import (
    GroundTruthDataset,
    GroundTruthScenarioRecord,
    serialize_ground_truth,
)
from app.generation.scenarios import (
    GeneratedScenarioBundle,
    build_benign_cross_account_control,
    build_benign_looking_multistage,
    build_credential_probing_ato,
    build_distributed_campaign_ato,
    build_legitimate_baseline,
    build_mfa_fatigue_ato,
    build_support_social_engineering,
    build_transaction_velocity_attack,
)
from app.generation.validation import (
    DatasetValidationReport,
    compute_sha256_bytes,
    validate_generated_dataset,
)
from app.schemas.contracts import EventContract, EventType
from app.schemas.schema_validator import validate_against_contract_schema


class GenerationResult(BaseModel):
    """Structured result returned by `generate_dataset`."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    output_dir: Path
    event_count: int
    scenario_count: int
    attack_scenarios: int
    legitimate_scenarios: int
    artifact_sha256: dict[str, str]
    validation: DatasetValidationReport


def _atomic_write_text(target_path: Path, content: str) -> None:
    """Write text atomically via temp file in target directory + os.replace."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(target_path.parent),
        prefix=f".{target_path.name}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target_path)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _plan_scenario_slots(
    config: DatasetGenerationConfig,
) -> tuple[list[ScenarioType], list[ScenarioType]]:
    """Deterministically plan legitimate and attack scenario slots matching config."""
    total = config.num_scenarios
    legit_target = round(total * config.legitimate_ratio)
    legit_target = max(0, min(total, legit_target))
    attack_target = total - legit_target

    legit_slots: list[ScenarioType] = []
    if legit_target >= 2:
        # Reserve one pair (2 slots) for benign cross-account control
        legit_slots.append(ScenarioType.BENIGN_CROSS_ACCOUNT_CONTROL)
        remaining_legit = legit_target - 2
    else:
        remaining_legit = legit_target
    legit_slots.extend([ScenarioType.LEGITIMATE_BASELINE] * remaining_legit)

    attack_slots: list[ScenarioType] = []
    if attack_target > 0:
        single_types = [
            st for st in ATTACK_SCENARIO_TYPES if st != ScenarioType.DISTRIBUTED_CAMPAIGN_ATO
        ]
        # Ensure at least one distributed campaign pair (2 slots) whenever >= 2 attack slots
        remaining_atk = attack_target
        if config.scenario_weights is None:
            if remaining_atk >= 2:
                attack_slots.append(ScenarioType.DISTRIBUTED_CAMPAIGN_ATO)
                remaining_atk -= 2
            idx = 0
            while remaining_atk > 0:
                if remaining_atk >= 2 and idx % 6 == 4:
                    attack_slots.append(ScenarioType.DISTRIBUTED_CAMPAIGN_ATO)
                    remaining_atk -= 2
                else:
                    attack_slots.append(single_types[idx % len(single_types)])
                    remaining_atk -= 1
                idx += 1
        else:
            rng = random.Random(f"{config.seed}:slot_weights")
            weights = config.scenario_weights
            population = [ScenarioType(k) for k, v in weights.items() if v > 0]
            probs = [weights[str(k)] for k in population]
            while remaining_atk > 0:
                chosen = rng.choices(population, weights=probs, k=1)[0]
                if chosen == ScenarioType.DISTRIBUTED_CAMPAIGN_ATO:
                    if remaining_atk >= 2:
                        attack_slots.append(chosen)
                        remaining_atk -= 2
                    else:
                        fallback = [
                            p for p in population if p != ScenarioType.DISTRIBUTED_CAMPAIGN_ATO
                        ]
                        attack_slots.append(fallback[0] if fallback else single_types[0])
                        remaining_atk -= 1
                else:
                    attack_slots.append(chosen)
                    remaining_atk -= 1

    return legit_slots, attack_slots


def generate_dataset(
    config: DatasetGenerationConfig,
    output_dir: Path,
) -> GenerationResult:
    """Generate a reproducible synthetic dataset and validate all output artifacts."""
    rng = random.Random(config.seed)
    profiles = [make_account_profile(config.seed, idx) for idx in range(config.num_accounts)]
    legit_slots, attack_slots = _plan_scenario_slots(config)

    all_events: list[EventContract] = []
    gt_records: list[GroundTruthScenarioRecord] = []
    scenario_descriptions: dict[str, dict[str, Any]] = {}

    base_start: datetime = config.start_timestamp
    slot_cursor = 0
    account_cursor = 0

    def _next_account() -> dict[str, Any]:
        nonlocal account_cursor
        prof = profiles[account_cursor % len(profiles)]
        account_cursor += 1
        return prof

    def _next_pair() -> tuple[dict[str, Any], dict[str, Any]]:
        nonlocal account_cursor
        p_a = profiles[account_cursor % len(profiles)]
        p_b = profiles[(account_cursor + 1) % len(profiles)]
        account_cursor += 2
        return p_a, p_b

    # Build legitimate scenarios
    for l_idx, slot in enumerate(legit_slots):
        scn_start = advance_time(base_start, minutes=slot_cursor * 300 + rng.randint(0, 20))
        if slot == ScenarioType.BENIGN_CROSS_ACCOUNT_CONTROL:
            p_a, p_b = _next_pair()
            bundle = build_benign_cross_account_control(
                seed=config.seed,
                scenario_index=slot_cursor,
                profile_a=p_a,
                profile_b=p_b,
                start_time=scn_start,
            )
        else:
            prof = _next_account()
            bundle = build_legitimate_baseline(
                seed=config.seed,
                scenario_index=slot_cursor,
                account_profile=prof,
                start_time=scn_start,
                variant_index=l_idx,
            )
        all_events.extend(bundle.events)
        gt_records.extend(bundle.ground_truth_records)
        bucket = scenario_descriptions.setdefault(
            str(slot), {"count": 0, "description": bundle.summary_description}
        )
        bucket["count"] += len(bundle.ground_truth_records)
        slot_cursor += 1

    # Build attack scenarios
    campaign_variant_counter = 0
    for slot in attack_slots:
        scn_start = advance_time(base_start, minutes=slot_cursor * 300 + rng.randint(0, 20))
        bundle: GeneratedScenarioBundle
        if slot == ScenarioType.CREDENTIAL_PROBING_ATO:
            bundle = build_credential_probing_ato(
                seed=config.seed,
                scenario_index=slot_cursor,
                account_profile=_next_account(),
                start_time=scn_start,
            )
        elif slot == ScenarioType.SUPPORT_SOCIAL_ENGINEERING:
            bundle = build_support_social_engineering(
                seed=config.seed,
                scenario_index=slot_cursor,
                account_profile=_next_account(),
                start_time=scn_start,
            )
        elif slot == ScenarioType.MFA_FATIGUE_ATO:
            bundle = build_mfa_fatigue_ato(
                seed=config.seed,
                scenario_index=slot_cursor,
                account_profile=_next_account(),
                start_time=scn_start,
            )
        elif slot == ScenarioType.TRANSACTION_VELOCITY_ATTACK:
            bundle = build_transaction_velocity_attack(
                seed=config.seed,
                scenario_index=slot_cursor,
                account_profile=_next_account(),
                start_time=scn_start,
            )
        elif slot == ScenarioType.DISTRIBUTED_CAMPAIGN_ATO:
            p_a, p_b = _next_pair()
            bundle = build_distributed_campaign_ato(
                seed=config.seed,
                scenario_index=slot_cursor,
                profile_a=p_a,
                profile_b=p_b,
                start_time=scn_start,
                campaign_variant=campaign_variant_counter,
            )
            campaign_variant_counter += 1
        else:
            bundle = build_benign_looking_multistage(
                seed=config.seed,
                scenario_index=slot_cursor,
                account_profile=_next_account(),
                start_time=scn_start,
            )
        all_events.extend(bundle.events)
        gt_records.extend(bundle.ground_truth_records)
        bucket = scenario_descriptions.setdefault(
            str(slot), {"count": 0, "description": bundle.summary_description}
        )
        bucket["count"] += len(bundle.ground_truth_records)
        slot_cursor += 1

    # Optional non-malicious background noise events
    if config.include_noise_events and config.noise_events_per_account > 0:
        for acct_idx, prof in enumerate(profiles):
            for n_idx in range(config.noise_events_per_account):
                noise_ts = advance_time(
                    base_start,
                    minutes=acct_idx * 45 + n_idx * 30 + rng.randint(1, 10),
                )
                all_events.append(
                    build_event(
                        seed=config.seed,
                        scenario_id="noise_background",
                        account_id=prof["account_id"],
                        position=n_idx,
                        event_type=EventType.LOGIN_ATTEMPT,
                        event_timestamp=noise_ts,
                        channel=prof["preferred_channel"],
                        device_id=prof["known_device_id"],
                        ip_address=prof["home_ip"],
                        attributes={
                            "success": True,
                            "auth_method": "session_refresh",
                            "country": "US",
                        },
                        tag=f"noise_{acct_idx}_{n_idx}",
                    )
                )

    # Sort events deterministically by (event_timestamp, event_id)
    sorted_events = sorted(all_events, key=lambda e: (e.event_timestamp, e.event_id))

    # Validate every EventContract against Pydantic + root JSON schema BEFORE writing
    event_lines: list[str] = []
    for evt in sorted_events:
        dumped = evt.model_dump(mode="json")
        validate_against_contract_schema("event", dumped)
        event_lines.append(json.dumps(dumped, sort_keys=True))
    events_content = "\n".join(event_lines) + "\n"

    config_digest = hashlib.sha256(
        json.dumps(config.model_dump(mode="json"), sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    dataset_id = f"ds_trailguard_s{config.seed}_{config_digest}"

    gt_dataset = GroundTruthDataset(
        dataset_id=dataset_id,
        seed=config.seed,
        generator_version=GENERATOR_VERSION,
        scenarios=sorted(gt_records, key=lambda s: s.scenario_id),
    )
    gt_content = serialize_ground_truth(gt_dataset)

    scenario_dist = Counter(rec.scenario_type for rec in gt_dataset.scenarios)
    event_type_dist = Counter(str(evt.event_type) for evt in sorted_events)
    attack_scenarios_count = sum(1 for rec in gt_dataset.scenarios if rec.is_attack)
    legitimate_scenarios_count = len(gt_dataset.scenarios) - attack_scenarios_count

    summary_payload = {
        "dataset_id": dataset_id,
        "seed": config.seed,
        "generator_version": GENERATOR_VERSION,
        "scenario_count": len(gt_dataset.scenarios),
        "scenario_types": {
            k: scenario_descriptions[k] for k in sorted(scenario_descriptions.keys())
        },
    }
    summary_content = json.dumps(summary_payload, indent=2, sort_keys=True) + "\n"

    artifact_sha256 = {
        "events.jsonl": compute_sha256_bytes(events_content.encode("utf-8")),
        "ground_truth/ground_truth.json": compute_sha256_bytes(gt_content.encode("utf-8")),
        "scenario_summary.json": compute_sha256_bytes(summary_content.encode("utf-8")),
    }

    manifest_payload = {
        "dataset_id": dataset_id,
        "seed": config.seed,
        "generator_version": GENERATOR_VERSION,
        "configuration": config.model_dump(mode="json"),
        "event_count": len(sorted_events),
        "account_count": len({e.account_id for e in sorted_events}),
        "scenario_count": len(gt_dataset.scenarios),
        "aggregate_counts": {
            "attack_scenarios": attack_scenarios_count,
            "legitimate_scenarios": legitimate_scenarios_count,
        },
        "scenario_distribution": dict(sorted(scenario_dist.items())),
        "event_type_distribution": dict(sorted(event_type_dist.items())),
        "artifact_sha256": artifact_sha256,
    }
    manifest_content = json.dumps(manifest_payload, indent=2, sort_keys=True) + "\n"

    resolved_out = output_dir.resolve()
    _atomic_write_text(resolved_out / "events.jsonl", events_content)
    _atomic_write_text(resolved_out / "ground_truth" / "ground_truth.json", gt_content)
    _atomic_write_text(resolved_out / "scenario_summary.json", summary_content)
    _atomic_write_text(resolved_out / "dataset_manifest.json", manifest_content)

    validation = validate_generated_dataset(resolved_out)
    if not validation.valid:
        raise ValueError(f"Generated dataset failed validation: {validation.errors}")

    return GenerationResult(
        dataset_id=dataset_id,
        output_dir=resolved_out,
        event_count=len(sorted_events),
        scenario_count=len(gt_dataset.scenarios),
        attack_scenarios=attack_scenarios_count,
        legitimate_scenarios=legitimate_scenarios_count,
        artifact_sha256=artifact_sha256,
        validation=validation,
    )


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="TrailGuard reproducible synthetic dataset and scenario generator.",
    )
    parser.add_argument("--seed", type=int, default=42, help="Deterministic integer seed.")
    parser.add_argument(
        "--accounts",
        type=int,
        default=20,
        help="Number of synthetic accounts (>=2).",
    )
    parser.add_argument("--scenarios", type=int, default=30, help="Number of scenarios (>=1).")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("../fixtures/generated"),
        help="Output directory for generated dataset artifacts.",
    )
    parser.add_argument(
        "--start-timestamp",
        type=str,
        default="2026-12-01T08:00:00Z",
        help="Simulation UTC start timestamp ending in 'Z'.",
    )
    parser.add_argument(
        "--legitimate-ratio",
        type=float,
        default=0.5,
        help="Target ratio of legitimate scenarios in [0.0, 1.0].",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for dataset generation."""
    args = _parse_args(argv)
    try:
        config = DatasetGenerationConfig(
            seed=args.seed,
            num_accounts=args.accounts,
            num_scenarios=args.scenarios,
            start_timestamp=args.start_timestamp,
            legitimate_ratio=args.legitimate_ratio,
        )
        result = generate_dataset(config, args.output)
    except (ValidationError, ValueError) as exc:
        print(f"Configuration or generation error: {exc}", file=sys.stderr)
        return 2

    print(
        json.dumps(
            {
                "dataset_id": result.dataset_id,
                "output_dir": str(result.output_dir),
                "event_count": result.event_count,
                "scenario_count": result.scenario_count,
                "attack_scenarios": result.attack_scenarios,
                "legitimate_scenarios": result.legitimate_scenarios,
                "artifact_sha256": result.artifact_sha256,
                "validation_passed": result.validation.valid,
                "campaign_pairs_verified": result.validation.campaign_pairs_verified,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
