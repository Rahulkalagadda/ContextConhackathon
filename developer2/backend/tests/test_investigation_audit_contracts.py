"""Contract validation tests for Investigation and Decision Audit schemas."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from jsonschema import ValidationError as JsonSchemaValidationError
from pydantic import ValidationError as PydanticValidationError

from app.schemas.contracts import (
    AuditContract,
    InvestigationContract,
    InvestigationStatus,
    MemoryNamespace,
    RecommendedAction,
    RiskBand,
)
from app.schemas.schema_validator import (
    validate_against_contract_schema,
    validate_contract_roundtrip,
)


def _sample_investigation() -> dict[str, Any]:
    return {
        "investigation_id": "inv_phase5_001",
        "account_id": "acct_synth_0001",
        "risk_score": 78.5,
        "risk_band": "critical",
        "status": "escalated",
        "timeline": [
            {
                "timestamp": "2026-12-05T09:05:00Z",
                "actor": "support_agent",
                "event_summary": "Detected MFA bypass request in support ticket.",
                "ref_id": "sig_sup_001",
            },
            {
                "timestamp": "2026-12-05T09:02:00Z",
                "actor": "transaction_agent",
                "event_summary": "Flagged out-of-order test entry preserved verbatim.",
                "ref_id": None,
            },
        ],
        "recommendation": "escalate_review",
    }


def _sample_audit() -> dict[str, Any]:
    return {
        "trace_id": "trace_phase5_001",
        "event_ids": ["evt_001", "evt_002"],
        "signal_ids": ["sig_001", "sig_002"],
        "memory_refs": [
            {
                "namespace": "SentinelX-Raw-Signals",
                "memory_id": "mem_raw_001",
                "summary": "Provisional support social-engineering signal.",
            },
            {
                "namespace": "SentinelX-Confirmed-Patterns",
                "memory_id": "mem_pat_001",
                "summary": "Confirmed SIM-swap + rapid transfer campaign.",
            },
        ],
        "score_components": {
            "support_social_engineering": 28.0,
            "transaction_new_beneficiary": 18.5,
            "confirmed_pattern_match": 32.0,
        },
        "rule_version": "dev2-audit-v1.0",
        "recommendation": "temporary_lock",
        "created_at": "2026-12-05T09:10:00Z",
    }


def test_investigation_valid_boundaries_enums_and_timeline_order() -> None:
    for boundary_score in (0, 0.0, 100, 100.0):
        payload = _sample_investigation()
        payload["risk_score"] = boundary_score
        model = InvestigationContract.model_validate(payload)
        dumped = validate_contract_roundtrip("investigation", model)
        # Timeline order must be preserved verbatim even if timestamps are non-monotonic
        assert [t["actor"] for t in dumped["timeline"]] == [
            "support_agent",
            "transaction_agent",
        ]
        assert dumped["timeline"][0]["ref_id"] == "sig_sup_001"
        assert dumped["timeline"][1]["ref_id"] is None

    # Omitted optional ref_id also succeeds
    omitted_ref = _sample_investigation()
    del omitted_ref["timeline"][1]["ref_id"]
    model_omitted = InvestigationContract.model_validate(omitted_ref)
    validate_contract_roundtrip("investigation", model_omitted)

    for band in RiskBand:
        p = _sample_investigation()
        p["risk_band"] = str(band)
        validate_contract_roundtrip("investigation", InvestigationContract.model_validate(p))

    for status in InvestigationStatus:
        p = _sample_investigation()
        p["status"] = str(status)
        validate_contract_roundtrip("investigation", InvestigationContract.model_validate(p))

    for action in RecommendedAction:
        p = _sample_investigation()
        p["recommendation"] = str(action)
        validate_contract_roundtrip("investigation", InvestigationContract.model_validate(p))


@pytest.mark.parametrize(
    "bad_score",
    [-0.01, -1, 100.01, 150, True, False, float("nan"), float("inf")],
)
def test_investigation_invalid_risk_scores_rejected(bad_score: Any) -> None:
    payload = _sample_investigation()
    payload["risk_score"] = bad_score
    with pytest.raises(PydanticValidationError):
        InvestigationContract.model_validate(payload)


def test_investigation_rejects_invalid_enums_timestamps_missing_and_extra_fields() -> None:
    bad_band = _sample_investigation()
    bad_band["risk_band"] = "extreme"
    with pytest.raises(PydanticValidationError):
        InvestigationContract.model_validate(bad_band)

    bad_status = _sample_investigation()
    bad_status["status"] = "archived"
    with pytest.raises(PydanticValidationError):
        InvestigationContract.model_validate(bad_status)

    bad_ts = _sample_investigation()
    bad_ts["timeline"][0]["timestamp"] = "2026-12-05T09:05:00+05:30"
    with pytest.raises(PydanticValidationError):
        InvestigationContract.model_validate(bad_ts)
    with pytest.raises(JsonSchemaValidationError):
        validate_against_contract_schema("investigation", bad_ts)

    bad_timeline_extra = _sample_investigation()
    bad_timeline_extra["timeline"][0]["extra_key"] = "nope"
    with pytest.raises(PydanticValidationError):
        InvestigationContract.model_validate(bad_timeline_extra)
    with pytest.raises(JsonSchemaValidationError):
        validate_against_contract_schema("investigation", bad_timeline_extra)

    bad_extra = _sample_investigation()
    bad_extra["is_attack"] = True
    with pytest.raises(PydanticValidationError):
        InvestigationContract.model_validate(bad_extra)
    with pytest.raises(JsonSchemaValidationError):
        validate_against_contract_schema("investigation", bad_extra)

    for required_key in (
        "investigation_id",
        "account_id",
        "risk_score",
        "risk_band",
        "status",
        "timeline",
        "recommendation",
    ):
        missing = deepcopy(_sample_investigation())
        del missing[required_key]
        with pytest.raises(PydanticValidationError):
            InvestigationContract.model_validate(missing)
        with pytest.raises(JsonSchemaValidationError):
            validate_against_contract_schema("investigation", missing)


def test_audit_valid_namespaces_score_components_and_roundtrip() -> None:
    payload = _sample_audit()
    model = AuditContract.model_validate(payload)
    dumped = validate_contract_roundtrip("audit", model)
    assert dumped["trace_id"] == "trace_phase5_001"
    assert dumped["event_ids"] == ["evt_001", "evt_002"]
    assert dumped["signal_ids"] == ["sig_001", "sig_002"]
    assert len(dumped["memory_refs"]) == 2
    assert dumped["score_components"]["confirmed_pattern_match"] == 32.0
    assert dumped["created_at"].endswith("Z")

    for ns in MemoryNamespace:
        p = _sample_audit()
        p["memory_refs"] = [
            {"namespace": str(ns), "memory_id": "mem_1", "summary": "Verified ref"}
        ]
        validate_contract_roundtrip("audit", AuditContract.model_validate(p))

    # Zero score component is allowed (>= 0.0)
    zero_comp = _sample_audit()
    zero_comp["score_components"] = {"baseline": 0.0}
    validate_contract_roundtrip("audit", AuditContract.model_validate(zero_comp))


def test_audit_rejects_invalid_memory_refs_scores_timestamps_missing_and_extra() -> None:
    bad_ns = _sample_audit()
    bad_ns["memory_refs"][0]["namespace"] = "SentinelX-Unknown"
    with pytest.raises(PydanticValidationError):
        AuditContract.model_validate(bad_ns)
    with pytest.raises(JsonSchemaValidationError):
        validate_against_contract_schema("audit", bad_ns)

    bad_mem_extra = _sample_audit()
    bad_mem_extra["memory_refs"][0]["unexpected"] = 1
    with pytest.raises(PydanticValidationError):
        AuditContract.model_validate(bad_mem_extra)

    for bad_val in (-0.1, True, float("nan"), float("inf")):
        bad_score = _sample_audit()
        bad_score["score_components"]["rule_x"] = bad_val
        with pytest.raises(PydanticValidationError):
            AuditContract.model_validate(bad_score)

    bad_blank_key = _sample_audit()
    bad_blank_key["score_components"] = {"  ": 5.0}
    with pytest.raises(PydanticValidationError):
        AuditContract.model_validate(bad_blank_key)

    bad_ts = _sample_audit()
    bad_ts["created_at"] = "2026-12-05 09:10:00"
    with pytest.raises(PydanticValidationError):
        AuditContract.model_validate(bad_ts)
    with pytest.raises(JsonSchemaValidationError):
        validate_against_contract_schema("audit", bad_ts)

    bad_extra = _sample_audit()
    bad_extra["ground_truth"] = "attack"
    with pytest.raises(PydanticValidationError):
        AuditContract.model_validate(bad_extra)
    with pytest.raises(JsonSchemaValidationError):
        validate_against_contract_schema("audit", bad_extra)

    for required_key in (
        "trace_id",
        "event_ids",
        "signal_ids",
        "memory_refs",
        "score_components",
        "rule_version",
        "recommendation",
        "created_at",
    ):
        missing = deepcopy(_sample_audit())
        del missing[required_key]
        with pytest.raises(PydanticValidationError):
            AuditContract.model_validate(missing)
        with pytest.raises(JsonSchemaValidationError):
            validate_against_contract_schema("audit", missing)
