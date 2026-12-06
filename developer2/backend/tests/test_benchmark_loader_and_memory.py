"""Tests for Phase 6 dataset loader integrity and local memory adapters."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.benchmark.dataset_loader import (
    DatasetAccessError,
    DatasetIntegrityError,
    list_available_datasets,
    load_dataset,
)
from app.benchmark.memory import (
    InMemoryExperimentAdapter,
    MemoryQuery,
    MemoryRecord,
    TrustedPatternFixtureAdapter,
    build_raw_signal_memory_record,
    retrieve_for_event,
)
from app.generation.config import DatasetGenerationConfig
from app.generation.dataset_generator import generate_dataset
from app.schemas.contracts import EventContract, MemoryNamespace, SignalContract


def _make_event(
    event_id: str,
    account_id: str,
    ts: str,
    *,
    device_id: str | None = "dev_1",
    ip_address: str | None = "198.51.100.1",
    attributes: dict[str, object] | None = None,
) -> EventContract:
    return EventContract.model_validate(
        {
            "event_id": event_id,
            "account_id": account_id,
            "event_type": "support_ticket",
            "event_timestamp": ts,
            "channel": "support_portal",
            "device_id": device_id,
            "ip_address": ip_address,
            "attributes": attributes if attributes is not None else {},
        }
    )


def _make_signal(
    signal_id: str,
    account_id: str,
    event_id: str,
    ts: str,
    *,
    device_id: str | None = "dev_1",
    ip_address: str | None = "198.51.100.1",
) -> SignalContract:
    entities = [
        {"entity_type": "account", "entity_id": account_id, "relationship": "target_account"}
    ]
    if device_id:
        entities.append(
            {"entity_type": "device", "entity_id": device_id, "relationship": "event_device"}
        )
    if ip_address:
        entities.append(
            {"entity_type": "ip_address", "entity_id": ip_address, "relationship": "source_ip"}
        )
    return SignalContract.model_validate(
        {
            "signal_id": signal_id,
            "agent_id": "support_agent",
            "account_id": account_id,
            "event_id": event_id,
            "signal_type": "support_social_engineering_indicators",
            "severity": "high",
            "confidence": 0.86,
            "observed_at": ts,
            "evidence": [
                {"key": "indicators", "value": "bypass_mfa_requested", "description": "SE flag"}
            ],
            "related_entities": entities,
            "recommended_action": "escalate_review",
        }
    )


def test_dataset_loader_validates_integrity_and_rejects_traversal(tmp_path: Path) -> None:
    fixtures_root = tmp_path / "fixtures"
    ds_dir = fixtures_root / "generated"
    generate_dataset(DatasetGenerationConfig(seed=42, num_accounts=8, num_scenarios=10), ds_dir)

    catalog = list_available_datasets(fixtures_root)
    assert [c.dataset_id for c in catalog] == ["generated"]

    loaded = load_dataset(fixtures_root, "generated")
    assert loaded.dataset_id == "generated"
    assert loaded.event_count == len(loaded.events)
    assert loaded.event_count > 0

    # Path traversal and external paths rejected
    for bad_id in ("../secret", "..\\secret", "/etc/passwd", "missing_ds", "a/b"):
        with pytest.raises(DatasetAccessError):
            load_dataset(fixtures_root, bad_id)


def test_dataset_loader_rejects_corrupt_duplicates_and_order_violations(tmp_path: Path) -> None:
    fixtures_root = tmp_path / "fixtures"
    ds_dir = fixtures_root / "bad_ds"
    ds_dir.mkdir(parents=True)

    # 1. Invalid JSONL
    (ds_dir / "events.jsonl").write_text("{not_json\n", encoding="utf-8")
    with pytest.raises(DatasetIntegrityError):
        load_dataset(fixtures_root, "bad_ds")

    # 2. Invalid Event contract
    (ds_dir / "events.jsonl").write_text(json.dumps({"event_id": "e1"}) + "\n", encoding="utf-8")
    with pytest.raises(DatasetIntegrityError):
        load_dataset(fixtures_root, "bad_ds")

    # 3. Duplicate event_id
    e1 = _make_event("evt_dup", "acct_1", "2026-12-05T10:00:00Z").model_dump(mode="json")
    (ds_dir / "events.jsonl").write_text(
        json.dumps(e1) + "\n" + json.dumps(e1) + "\n", encoding="utf-8"
    )
    with pytest.raises(DatasetIntegrityError, match="duplicate"):
        load_dataset(fixtures_root, "bad_ds")

    # 4. Chronological ordering violation
    e_later = _make_event("evt_2", "acct_1", "2026-12-05T11:00:00Z").model_dump(mode="json")
    e_earlier = _make_event("evt_1", "acct_1", "2026-12-05T10:00:00Z").model_dump(mode="json")
    (ds_dir / "events.jsonl").write_text(
        json.dumps(e_later) + "\n" + json.dumps(e_earlier) + "\n", encoding="utf-8"
    )
    with pytest.raises(DatasetIntegrityError, match="chronological"):
        load_dataset(fixtures_root, "bad_ds")

    # 5. SHA-256 manifest mismatch
    gen_dir = fixtures_root / "tampered"
    generate_dataset(DatasetGenerationConfig(seed=42, num_accounts=6, num_scenarios=8), gen_dir)
    manifest_path = gen_dir / "dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifact_sha256"]["events.jsonl"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(DatasetIntegrityError, match="SHA-256"):
        load_dataset(fixtures_root, "tampered")

    # 6. Forbidden ground-truth key inside event
    shutil.rmtree(gen_dir)
    bad_gt_dir = fixtures_root / "gt_leak"
    bad_gt_dir.mkdir(parents=True)
    leaked = {**e_earlier, "is_attack": True}
    (bad_gt_dir / "events.jsonl").write_text(json.dumps(leaked) + "\n", encoding="utf-8")
    with pytest.raises(DatasetIntegrityError, match="forbidden"):
        load_dataset(fixtures_root, "gt_leak")


def test_in_memory_adapter_grounding_cross_account_limit_and_isolation(tmp_path: Path) -> None:
    adapter = InMemoryExperimentAdapter()
    assert adapter.count() == 0

    evt_a = _make_event(
        "evt_a1",
        "acct_a",
        "2026-12-05T09:00:00Z",
        device_id="dev_a",
        ip_address="203.0.113.10",
        attributes={"asn": "AS64512", "recovery_script_signature": "script_v1"},
    )
    sig_a = _make_signal(
        "sig_a1",
        "acct_a",
        "evt_a1",
        "2026-12-05T09:00:00Z",
        device_id="dev_a",
        ip_address="203.0.113.10",
    )
    rec_a = build_raw_signal_memory_record(sig_a, evt_a)
    assert adapter.write(rec_a) is True
    # Duplicate write is idempotent
    assert adapter.write(rec_a) is False
    assert adapter.count() == 1

    # Unrelated account with no shared entity/attribute retrieves nothing
    evt_unrelated = _make_event(
        "evt_u1",
        "acct_unrelated",
        "2026-12-05T10:00:00Z",
        device_id="dev_u",
        ip_address="198.51.100.99",
        attributes={"asn": "AS64496"},
    )
    res_unrelated = retrieve_for_event(
        adapter=adapter,
        event=evt_unrelated,
        enabled=True,
        allowed_namespaces=(MemoryNamespace.RAW_SIGNALS, MemoryNamespace.CONFIRMED_PATTERNS),
        max_results=10,
    )
    assert res_unrelated.status == "retrieved_empty"
    assert res_unrelated.records == []

    # Account B with grounded shared ASN retrieves Account A's pattern
    evt_b = _make_event(
        "evt_b1",
        "acct_b",
        "2026-12-05T10:00:00Z",
        device_id="dev_b",
        ip_address="203.0.113.11",
        attributes={"asn": "AS64512"},
    )
    res_b = retrieve_for_event(
        adapter=adapter,
        event=evt_b,
        enabled=True,
        allowed_namespaces=(MemoryNamespace.RAW_SIGNALS, MemoryNamespace.CONFIRMED_PATTERNS),
        max_results=10,
    )
    assert res_b.status == "retrieved_with_records"
    assert res_b.retrieved_memory_ids == [rec_a.memory_id]
    assert "attr:asn=AS64512" in res_b.match_reasons[rec_a.memory_id]

    # Namespace filter excludes RAW_SIGNALS when only CONFIRMED_PATTERNS allowed
    res_confirmed_only = retrieve_for_event(
        adapter=adapter,
        event=evt_b,
        enabled=True,
        allowed_namespaces=(MemoryNamespace.CONFIRMED_PATTERNS,),
        max_results=10,
    )
    assert res_confirmed_only.records == []

    # Future memory cannot be retrieved for an earlier timestamp
    res_past = adapter.retrieve(
        MemoryQuery(
            account_id="acct_a",
            event_id="evt_past",
            observed_at="2026-12-05T08:00:00Z",
        )
    )
    assert res_past == ([], {})

    # Same-event self-retrieval blocked
    res_self = adapter.retrieve(
        MemoryQuery(
            account_id="acct_a",
            event_id="evt_a1",
            observed_at="2026-12-05T09:00:00Z",
        )
    )
    assert res_self == ([], {})

    # Max results limit & deterministic ordering
    for idx in range(5):
        ts = f"2026-12-05T09:0{idx}:00Z"
        e = _make_event(f"evt_lim_{idx}", "acct_lim", ts)
        s = _make_signal(f"sig_lim_{idx}", "acct_lim", f"evt_lim_{idx}", ts)
        adapter.write(build_raw_signal_memory_record(s, e))

    limited, _ = adapter.retrieve(
        MemoryQuery(
            account_id="acct_lim",
            event_id="evt_lim_now",
            observed_at="2026-12-05T10:00:00Z",
            max_results=2,
        )
    )
    assert len(limited) == 2

    # Confirmed Patterns empty without trusted fixture
    assert TrustedPatternFixtureAdapter(None).load_trusted_patterns() == []
    assert TrustedPatternFixtureAdapter(tmp_path / "missing.json").load_trusted_patterns() == []

    # Ground-truth keys forbidden in MemoryRecord
    with pytest.raises(ValidationError):
        MemoryRecord(
            memory_id="mem_bad",
            namespace=MemoryNamespace.RAW_SIGNALS,
            account_id="acct_1",
            source_agent_id="support_agent",
            source_event_id="evt_1",
            source_signal_id="sig_1",
            signal_type="support_social_engineering_indicators",
            severity="high",
            confidence=0.8,
            observed_at="2026-12-05T10:00:00Z",
            recommended_action="monitor",
            summary="bad",
            searchable_attributes={"is_attack": "true"},
        )

    adapter.reset()
    assert adapter.count() == 0
