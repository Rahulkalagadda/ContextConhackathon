"""Contract validation tests against canonical `/contracts/*.schema.json` and Pydantic."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from jsonschema import ValidationError as JsonSchemaValidationError
from pydantic import ValidationError as PydanticValidationError

from app.schemas.contracts import (
    AuditContract,
    BenchmarkContract,
    EventContract,
    InvestigationContract,
    SignalContract,
)
from app.schemas.schema_validator import (
    CONTRACT_SCHEMA_FILES,
    load_contract_schema,
    validate_against_contract_schema,
)


def _valid_event() -> dict[str, Any]:
    return {
        "event_id": "evt_tx_001",
        "account_id": "acct_001",
        "event_type": "transaction_initiated",
        "event_timestamp": "2026-12-05T10:15:30Z",
        "channel": "web",
        "device_id": "dev_001",
        "ip_address": "198.51.100.42",
        "attributes": {"amount": 4500.0, "currency": "USD", "beneficiary_id": "ben_99"},
    }


def _valid_signal() -> dict[str, Any]:
    return {
        "signal_id": "sig_tx_001",
        "agent_id": "transaction_agent",
        "account_id": "acct_001",
        "event_id": "evt_tx_001",
        "signal_type": "unusual_transaction_amount",
        "severity": "high",
        "confidence": 0.87,
        "observed_at": "2026-12-05T10:15:31Z",
        "evidence": [
            {
                "key": "amount_usd",
                "value": 4500.0,
                "description": "Transaction exceeds 30-day account baseline.",
            }
        ],
        "related_entities": [
            {"entity_type": "account", "entity_id": "acct_001", "relationship": "target_account"},
            {"entity_type": "device", "entity_id": "dev_001", "relationship": "event_device"},
        ],
        "recommended_action": "step_up_mfa",
    }


def _valid_investigation() -> dict[str, Any]:
    return {
        "investigation_id": "inv_001",
        "account_id": "acct_001",
        "risk_score": 82.5,
        "risk_band": "critical",
        "status": "escalated",
        "timeline": [
            {
                "timestamp": "2026-12-05T10:15:30Z",
                "actor": "transaction_agent",
                "event_summary": "Flagged high-value transfer to new beneficiary.",
                "ref_id": "sig_tx_001",
            }
        ],
        "recommendation": "escalate_review",
    }


def _valid_audit() -> dict[str, Any]:
    return {
        "trace_id": "trace_001",
        "event_ids": ["evt_tx_001"],
        "signal_ids": ["sig_tx_001"],
        "memory_refs": [
            {
                "namespace": "SentinelX-Confirmed-Patterns",
                "memory_id": "pat_001",
                "summary": "Matched confirmed SIM-swap + rapid transfer pattern.",
            }
        ],
        "score_components": {"unusual_amount": 32.5, "confirmed_pattern": 25.0},
        "rule_version": "dev2-mock-v1.0",
        "recommendation": "escalate_review",
        "created_at": "2026-12-05T10:16:00Z",
    }


def _valid_benchmark() -> dict[str, Any]:
    return {
        "run_id": "bench_run_001",
        "mode": "shared_memory",
        "status": "completed",
        "metrics": {
            "precision": 0.92,
            "recall": 0.88,
            "false_positive_rate": 0.04,
            "events_processed": 250,
            "notes": "Synthetic replay",
        },
        "progress": 100.0,
        "report_url": "/api/v1/benchmarks/bench_run_001/report",
    }


@pytest.mark.parametrize("contract_name", list(CONTRACT_SCHEMA_FILES.keys()))
def test_all_five_canonical_schemas_load(contract_name: str) -> None:
    schema = load_contract_schema(contract_name)  # type: ignore[arg-type]
    assert schema["additionalProperties"] is False


@pytest.mark.parametrize(
    ("contract_name", "model_cls", "payload"),
    [
        ("event", EventContract, _valid_event()),
        ("signal", SignalContract, _valid_signal()),
        ("investigation", InvestigationContract, _valid_investigation()),
        ("audit", AuditContract, _valid_audit()),
        ("benchmark", BenchmarkContract, _valid_benchmark()),
    ],
)
def test_valid_payloads_pass_pydantic_and_json_schema(
    contract_name: str,
    model_cls: type[Any],
    payload: dict[str, Any],
) -> None:
    instance = model_cls.model_validate(payload)
    dumped = instance.model_dump(mode="json")
    validate_against_contract_schema(contract_name, dumped)  # type: ignore[arg-type]


def test_nullable_fields_accepted_when_none() -> None:
    evt = _valid_event()
    evt["device_id"] = None
    evt["ip_address"] = None
    dumped_evt = EventContract.model_validate(evt).model_dump(mode="json")
    validate_against_contract_schema("event", dumped_evt)

    inv = _valid_investigation()
    inv["timeline"][0]["ref_id"] = None
    dumped_inv = InvestigationContract.model_validate(inv).model_dump(mode="json")
    validate_against_contract_schema("investigation", dumped_inv)

    bench = _valid_benchmark()
    bench["report_url"] = None
    dumped_bench = BenchmarkContract.model_validate(bench).model_dump(mode="json")
    validate_against_contract_schema("benchmark", dumped_bench)


@pytest.mark.parametrize(
    ("contract_name", "model_cls", "payload"),
    [
        ("event", EventContract, _valid_event()),
        ("signal", SignalContract, _valid_signal()),
        ("investigation", InvestigationContract, _valid_investigation()),
        ("audit", AuditContract, _valid_audit()),
        ("benchmark", BenchmarkContract, _valid_benchmark()),
    ],
)
def test_additional_properties_rejected(
    contract_name: str,
    model_cls: type[Any],
    payload: dict[str, Any],
) -> None:
    bad = deepcopy(payload)
    bad["unexpected_extra_field"] = "forbidden"
    with pytest.raises(PydanticValidationError):
        model_cls.model_validate(bad)
    with pytest.raises(JsonSchemaValidationError):
        validate_against_contract_schema(contract_name, bad)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad_timestamp",
    [
        "2026-12-05T10:15:30",
        "2026-12-05T10:15:30+05:30",
        "2026-12-05T10:15:30+00:00",
        "not-a-timestamp",
    ],
)
def test_non_utc_z_timestamps_rejected(bad_timestamp: str) -> None:
    bad_evt = _valid_event()
    bad_evt["event_timestamp"] = bad_timestamp
    with pytest.raises(PydanticValidationError):
        EventContract.model_validate(bad_evt)
    with pytest.raises(JsonSchemaValidationError):
        validate_against_contract_schema("event", bad_evt)


def test_invalid_enums_and_unsupported_related_entity_rejected() -> None:
    bad_evt = _valid_event()
    bad_evt["event_type"] = "wire_transfer_magic"
    with pytest.raises(PydanticValidationError):
        EventContract.model_validate(bad_evt)

    bad_sig = _valid_signal()
    bad_sig["related_entities"].append(
        {"entity_type": "beneficiary", "entity_id": "ben_99", "relationship": "payee"}
    )
    with pytest.raises(PydanticValidationError):
        SignalContract.model_validate(bad_sig)
    with pytest.raises(JsonSchemaValidationError):
        validate_against_contract_schema("signal", bad_sig)

    bad_bench = _valid_benchmark()
    bad_bench["mode"] = "hybrid_memory"
    with pytest.raises(PydanticValidationError):
        BenchmarkContract.model_validate(bad_bench)


def test_numeric_bounds_and_ip_validation_enforced() -> None:
    bad_sig = _valid_signal()
    bad_sig["confidence"] = 1.05
    with pytest.raises(PydanticValidationError):
        SignalContract.model_validate(bad_sig)

    bad_inv = _valid_investigation()
    bad_inv["risk_score"] = -1.0
    with pytest.raises(PydanticValidationError):
        InvestigationContract.model_validate(bad_inv)

    bad_audit = _valid_audit()
    bad_audit["score_components"]["negative_rule"] = -0.5
    with pytest.raises(PydanticValidationError):
        AuditContract.model_validate(bad_audit)

    bad_bench = _valid_benchmark()
    bad_bench["progress"] = 101.0
    with pytest.raises(PydanticValidationError):
        BenchmarkContract.model_validate(bad_bench)

    bad_ip_evt = _valid_event()
    bad_ip_evt["ip_address"] = "999.999.999.999"
    with pytest.raises(PydanticValidationError):
        EventContract.model_validate(bad_ip_evt)
