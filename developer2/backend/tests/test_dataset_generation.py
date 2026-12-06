"""Comprehensive tests for Phase 4 synthetic dataset generation and agent compatibility."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.agents.support_agent import SupportAgent, SupportContext
from app.agents.transaction_agent import TransactionAgent, TransactionContext
from app.generation.config import DatasetGenerationConfig, ScenarioType
from app.generation.dataset_generator import (
    _atomic_write_text,
    generate_dataset,
)
from app.generation.dataset_generator import (
    main as cli_main,
)
from app.generation.event_factory import make_account_profile
from app.generation.ground_truth import load_ground_truth
from app.generation.scenarios import extract_chronological_context
from app.generation.validation import compute_sha256_file, validate_generated_dataset
from app.schemas.contracts import EventContract, SignalContract
from app.schemas.schema_validator import validate_against_contract_schema


def _load_events_jsonl(path: Path) -> list[EventContract]:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [EventContract.model_validate(json.loads(line)) for line in lines]


def test_reproducibility_same_seed_identical_different_seed_differs(tmp_path: Path) -> None:
    out_a = tmp_path / "run_a"
    out_b = tmp_path / "run_b"
    out_diff = tmp_path / "run_diff"

    cfg = DatasetGenerationConfig(seed=42, num_accounts=12, num_scenarios=16)
    res_a = generate_dataset(cfg, out_a)
    res_b = generate_dataset(cfg, out_b)
    res_diff = generate_dataset(
        DatasetGenerationConfig(seed=99, num_accounts=12, num_scenarios=16),
        out_diff,
    )

    assert res_a.artifact_sha256 == res_b.artifact_sha256
    assert (out_a / "events.jsonl").read_bytes() == (out_b / "events.jsonl").read_bytes()
    assert (out_a / "ground_truth" / "ground_truth.json").read_bytes() == (
        out_b / "ground_truth" / "ground_truth.json"
    ).read_bytes()
    assert (out_a / "dataset_manifest.json").read_bytes() == (
        out_b / "dataset_manifest.json"
    ).read_bytes()

    assert res_a.artifact_sha256["events.jsonl"] != res_diff.artifact_sha256["events.jsonl"]


def test_events_contracts_timestamps_uniqueness_and_ordering(tmp_path: Path) -> None:
    out = tmp_path / "ds_contracts"
    cfg = DatasetGenerationConfig(seed=7, num_accounts=16, num_scenarios=24)
    res = generate_dataset(cfg, out)
    assert res.validation.valid is True

    raw_lines = (out / "events.jsonl").read_text(encoding="utf-8").splitlines()
    events = []
    for line in raw_lines:
        raw_obj = json.loads(line)
        assert raw_obj["event_timestamp"].endswith("Z")
        evt = EventContract.model_validate(raw_obj)
        validate_against_contract_schema("event", evt.model_dump(mode="json"))
        events.append(evt)

    event_ids = [e.event_id for e in events]
    assert len(event_ids) == len(set(event_ids))
    assert [(e.event_timestamp, e.event_id) for e in events] == sorted(
        [(e.event_timestamp, e.event_id) for e in events]
    )


def test_ground_truth_integrity_labels_and_campaigns(tmp_path: Path) -> None:
    out = tmp_path / "ds_gt"
    cfg = DatasetGenerationConfig(seed=42, num_accounts=20, num_scenarios=30, legitimate_ratio=0.5)
    generate_dataset(cfg, out)

    events = _load_events_jsonl(out / "events.jsonl")
    event_map = {e.event_id: e for e in events}
    gt = load_ground_truth(out / "ground_truth" / "ground_truth.json")

    assert len(gt.scenarios) == 30
    scenario_ids = [s.scenario_id for s in gt.scenarios]
    assert len(scenario_ids) == len(set(scenario_ids))

    legit_count = sum(1 for s in gt.scenarios if not s.is_attack)
    attack_count = sum(1 for s in gt.scenarios if s.is_attack)
    assert legit_count == 15
    assert attack_count == 15

    campaigns: dict[str, dict[str, Any]] = {}
    control_records = []
    for scn in gt.scenarios:
        for eid in scn.event_ids:
            assert eid in event_map
        for mid in scn.malicious_event_ids:
            assert mid in scn.event_ids

        if scn.is_attack:
            assert len(scn.malicious_event_ids) >= 1
            # Precursor events exist in attack scenarios and remain non-malicious
            if scn.scenario_type != str(ScenarioType.BENIGN_CROSS_ACCOUNT_CONTROL):
                assert len(scn.event_ids) > len(scn.malicious_event_ids)
        else:
            assert scn.malicious_event_ids == []

        if scn.campaign_id:
            campaigns.setdefault(scn.campaign_id, {})[scn.campaign_role] = scn
        if scn.scenario_type == str(ScenarioType.BENIGN_CROSS_ACCOUNT_CONTROL):
            control_records.append(scn)

    assert len(campaigns) >= 1
    for camp_id, pair in campaigns.items():
        assert "attack_a_seed" in pair and "attack_b_target" in pair, camp_id
        rec_a = pair["attack_a_seed"]
        rec_b = pair["attack_b_target"]
        assert rec_a.account_id != rec_b.account_id
        assert rec_a.attack_end_timestamp is not None
        assert rec_b.attack_start_timestamp is not None
        assert rec_b.attack_start_timestamp > rec_a.attack_end_timestamp

        # Behavioral similarity exists across Attack A and Attack B events
        attrs_a = [event_map[eid].attributes for eid in rec_a.malicious_event_ids]
        attrs_b = [event_map[eid].attributes for eid in rec_b.malicious_event_ids]
        asns_a = {a.get("asn") for a in attrs_a if a.get("asn")}
        asns_b = {b.get("asn") for b in attrs_b if b.get("asn")}
        assert asns_a & asns_b

    # Benign control pair is NOT labelled as an attack campaign
    assert len(control_records) >= 2
    for ctrl in control_records:
        assert ctrl.is_attack is False
        assert ctrl.campaign_id is None
        assert ctrl.malicious_event_ids == []


def test_cli_artifacts_hashes_and_invalid_config_rejection(tmp_path: Path) -> None:
    out = tmp_path / "cli_out"
    rc = cli_main(
        [
            "--seed",
            "42",
            "--accounts",
            "20",
            "--scenarios",
            "30",
            "--output",
            str(out),
            "--start-timestamp",
            "2026-12-01T08:00:00Z",
            "--legitimate-ratio",
            "0.5",
        ]
    )
    assert rc == 0
    assert (out / "events.jsonl").exists()
    assert (out / "ground_truth" / "ground_truth.json").exists()
    assert (out / "dataset_manifest.json").exists()
    assert (out / "scenario_summary.json").exists()

    manifest = json.loads((out / "dataset_manifest.json").read_text(encoding="utf-8"))
    assert manifest["event_count"] > 0
    assert manifest["scenario_count"] == 30
    assert manifest["aggregate_counts"] == {"attack_scenarios": 15, "legitimate_scenarios": 15}
    for rel_path, expected_hash in manifest["artifact_sha256"].items():
        assert compute_sha256_file(out / rel_path) == expected_hash

    report = validate_generated_dataset(out)
    assert report.valid is True
    assert report.hashes_verified is True

    # Invalid configuration rejected via Pydantic & CLI
    with pytest.raises(ValueError):
        DatasetGenerationConfig(num_accounts=1)
    with pytest.raises(ValueError):
        DatasetGenerationConfig(legitimate_ratio=1.5)
    bad_rc = cli_main(["--accounts", "1", "--output", str(out)])
    assert bad_rc == 2


def test_atomic_write_preserves_existing_file_on_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "events.jsonl"
    target.write_text("original_content\n", encoding="utf-8")

    def _fail_replace(src: Path, dst: Path) -> None:
        raise OSError("Simulated disk error")

    monkeypatch.setattr("app.generation.dataset_generator.os.replace", _fail_replace)
    with pytest.raises(OSError, match="Simulated disk error"):
        _atomic_write_text(target, "corrupted_partial\n")

    assert target.read_text(encoding="utf-8") == "original_content\n"
    leftover_tmps = [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert leftover_tmps == []


def test_generated_events_consumed_by_transaction_and_support_agents(tmp_path: Path) -> None:
    out = tmp_path / "agent_compat"
    cfg = DatasetGenerationConfig(seed=42, num_accounts=16, num_scenarios=24)
    generate_dataset(cfg, out)

    events = _load_events_jsonl(out / "events.jsonl")
    profiles = {
        p["account_id"]: p for p in (make_account_profile(42, i) for i in range(16))
    }

    tx_agent = TransactionAgent()
    sup_agent = SupportAgent()

    tx_signals: list[SignalContract] = []
    sup_signals: list[SignalContract] = []

    for evt in events:
        ctx_dict = extract_chronological_context(evt, events, profiles.get(evt.account_id))
        # Ensure strictly no future events in derived context
        assert all(
            prior.event_timestamp <= evt.event_timestamp
            for prior in ctx_dict["recent_events"]
        )

        if str(evt.event_type) == "transaction_initiated":
            sigs = tx_agent.analyze(
                evt,
                context=TransactionContext(
                    baseline_avg_amount=ctx_dict["baseline_avg_amount"],
                    known_beneficiaries=ctx_dict["known_beneficiaries"],
                    recent_transactions=ctx_dict["recent_transactions"],
                    recent_events=ctx_dict["recent_events"],
                ),
            )
            tx_signals.extend(sigs)
        elif str(evt.event_type) in {"support_ticket", "password_reset", "mfa_challenge"}:
            sigs = sup_agent.analyze(
                evt,
                context=SupportContext(
                    recent_support_events=ctx_dict["recent_support_events"],
                    recent_mfa_events=ctx_dict["recent_mfa_events"],
                    established_support_channels=ctx_dict["established_support_channels"],
                    known_device_ids=ctx_dict["known_device_ids"],
                    known_ip_addresses=ctx_dict["known_ip_addresses"],
                ),
            )
            sup_signals.extend(sigs)

    assert len(tx_signals) > 0
    assert len(sup_signals) > 0
    for sig in [*tx_signals, *sup_signals]:
        validate_against_contract_schema("signal", sig.model_dump(mode="json"))
