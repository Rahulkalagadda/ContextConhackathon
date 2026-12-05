"""Contract validation, fixture conformance, and TS/Python schema parity tests."""

from __future__ import annotations

import json
import re

import jsonschema
import pytest
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ValidationError

from app.core.config import DEFAULT_FIXTURES_DIR, REPO_ROOT
from app.schemas.contracts import (
    AgentId,
    AuditContract,
    BenchmarkContract,
    BenchmarkMode,
    BenchmarkStatus,
    Channel,
    EventContract,
    EventType,
    InvestigationContract,
    InvestigationStatus,
    RecommendedAction,
    RiskBand,
    SignalContract,
    SignalSeverity,
)

CONTRACTS_DIR = REPO_ROOT / "contracts"
TS_CONTRACTS_PATH = REPO_ROOT / "frontend" / "types" / "contracts.ts"

CONTRACT_CASES: list[tuple[str, str, type[BaseModel]]] = [
    ("events.json", "event.schema.json", EventContract),
    ("signals.json", "signal.schema.json", SignalContract),
    ("investigations.json", "investigation.schema.json", InvestigationContract),
    ("audits.json", "audit.schema.json", AuditContract),
    ("benchmarks.json", "benchmark.schema.json", BenchmarkContract),
]


def _load_schema(schema_filename: str) -> dict:
    return json.loads((CONTRACTS_DIR / schema_filename).read_text(encoding="utf-8"))


@pytest.mark.parametrize(("fixture_file", "schema_file", "model_cls"), CONTRACT_CASES)
def test_schema_is_valid_draft_2020_12(
    fixture_file: str,
    schema_file: str,
    model_cls: type[BaseModel],
) -> None:
    schema = _load_schema(schema_file)
    Draft202012Validator.check_schema(schema)
    assert set(schema["properties"].keys()) == set(model_cls.model_fields.keys())


@pytest.mark.parametrize(("fixture_file", "schema_file", "model_cls"), CONTRACT_CASES)
def test_fixtures_validate_against_json_schema_and_pydantic(
    fixture_file: str,
    schema_file: str,
    model_cls: type[BaseModel],
) -> None:
    schema = _load_schema(schema_file)
    records = json.loads((DEFAULT_FIXTURES_DIR / fixture_file).read_text(encoding="utf-8"))
    assert len(records) > 0

    for record in records:
        jsonschema.validate(instance=record, schema=schema)
        model_instance = model_cls.model_validate(record)
        round_trip = model_instance.model_dump(mode="json")
        jsonschema.validate(instance=round_trip, schema=schema)


def test_event_contract_validation_rules() -> None:
    # Optional fields omitted should validate cleanly.
    minimal = EventContract.model_validate(
        {
            "event_id": "evt_test_min",
            "account_id": "acct_test_1",
            "event_type": "login_attempt",
            "event_timestamp": "2026-12-05T10:00:00Z",
            "channel": "web",
            "attributes": {},
        }
    )
    assert minimal.device_id is None
    assert minimal.ip_address is None

    # Naive timestamp must be rejected.
    with pytest.raises(ValidationError):
        EventContract.model_validate(
            {
                "event_id": "evt_bad_ts",
                "account_id": "acct_test_1",
                "event_type": "login_attempt",
                "event_timestamp": "2026-12-05T10:00:00",
                "channel": "web",
                "attributes": {},
            }
        )

    # Non-UTC offset timestamp must be rejected.
    with pytest.raises(ValidationError):
        EventContract.model_validate(
            {
                "event_id": "evt_bad_offset",
                "account_id": "acct_test_1",
                "event_type": "login_attempt",
                "event_timestamp": "2026-12-05T10:00:00+05:30",
                "channel": "web",
                "attributes": {},
            }
        )

    # Invalid IP address must be rejected.
    with pytest.raises(ValidationError):
        EventContract.model_validate(
            {
                "event_id": "evt_bad_ip",
                "account_id": "acct_test_1",
                "event_type": "login_attempt",
                "event_timestamp": "2026-12-05T10:00:00Z",
                "channel": "web",
                "ip_address": "999.999.1.1",
                "attributes": {},
            }
        )

    # Undocumented extra field must be rejected.
    with pytest.raises(ValidationError):
        EventContract.model_validate(
            {
                "event_id": "evt_extra",
                "account_id": "acct_test_1",
                "event_type": "login_attempt",
                "event_timestamp": "2026-12-05T10:00:00Z",
                "channel": "web",
                "attributes": {},
                "unexpected": True,
            }
        )


def test_signal_investigation_audit_benchmark_bounds() -> None:
    with pytest.raises(ValidationError):
        SignalContract.model_validate(
            {
                "signal_id": "sig_bad_conf",
                "agent_id": "login_agent",
                "account_id": "acct_1",
                "event_id": "evt_1",
                "signal_type": "test",
                "severity": "low",
                "confidence": 1.2,
                "observed_at": "2026-12-05T10:00:00Z",
                "evidence": [],
                "related_entities": [],
                "recommended_action": "monitor",
            }
        )

    with pytest.raises(ValidationError):
        InvestigationContract.model_validate(
            {
                "investigation_id": "inv_bad_score",
                "account_id": "acct_1",
                "risk_score": 105.0,
                "risk_band": "critical",
                "status": "open",
                "timeline": [],
                "recommendation": "temporary_lock",
            }
        )

    with pytest.raises(ValidationError):
        AuditContract.model_validate(
            {
                "trace_id": "trace_bad_comp",
                "event_ids": ["evt_1"],
                "signal_ids": ["sig_1"],
                "memory_refs": [],
                "score_components": {"negative": -1.0},
                "rule_version": "v1",
                "recommendation": "allow",
                "created_at": "2026-12-05T10:00:00Z",
            }
        )

    with pytest.raises(ValidationError):
        BenchmarkContract.model_validate(
            {
                "run_id": "bench_bad_mode",
                "mode": "invalid_mode",
                "status": "queued",
                "metrics": {},
                "progress": 0.0,
            }
        )


def _extract_ts_interface_fields(ts_source: str, interface_name: str) -> dict[str, bool]:
    """Return mapping of field_name -> is_optional from a TypeScript interface block."""
    pattern = rf"export interface {interface_name}\s*\{{(.*?)\n\}}"
    match = re.search(pattern, ts_source, flags=re.DOTALL)
    assert match is not None, f"Missing TypeScript interface {interface_name}"

    fields: dict[str, bool] = {}
    for line in match.group(1).splitlines():
        cleaned = line.strip()
        if not cleaned or cleaned.startswith("//"):
            continue
        field_match = re.match(r"^([a-zA-Z0-9_]+)(\??):", cleaned)
        if field_match:
            fields[field_match.group(1)] = field_match.group(2) == "?"
    return fields


def _extract_ts_union_literals(ts_source: str, type_name: str) -> set[str]:
    pattern = rf"export type {type_name}\s*=\s*(.*?);"
    match = re.search(pattern, ts_source, flags=re.DOTALL)
    assert match is not None, f"Missing TypeScript type {type_name}"
    return set(re.findall(r'"([^"]+)"', match.group(1)))


def test_typescript_interfaces_match_backend_contracts() -> None:
    ts_source = TS_CONTRACTS_PATH.read_text(encoding="utf-8")

    interface_pairs: list[tuple[str, type[BaseModel], set[str]]] = [
        ("EventRecord", EventContract, {"device_id", "ip_address"}),
        ("SignalRecord", SignalContract, set()),
        ("InvestigationRecord", InvestigationContract, set()),
        ("AuditRecord", AuditContract, set()),
        ("BenchmarkRecord", BenchmarkContract, {"report_url"}),
    ]

    for ts_name, model_cls, expected_optional in interface_pairs:
        ts_fields = _extract_ts_interface_fields(ts_source, ts_name)
        py_fields = set(model_cls.model_fields.keys())
        assert set(ts_fields.keys()) == py_fields, f"Field mismatch for {ts_name}"
        for field_name, is_optional in ts_fields.items():
            assert is_optional == (field_name in expected_optional), (
                f"Optionality mismatch for {ts_name}.{field_name}"
            )

    enum_pairs = [
        ("EventType", EventType),
        ("Channel", Channel),
        ("AgentId", AgentId),
        ("SignalSeverity", SignalSeverity),
        ("RecommendedAction", RecommendedAction),
        ("RiskBand", RiskBand),
        ("InvestigationStatus", InvestigationStatus),
        ("BenchmarkMode", BenchmarkMode),
        ("BenchmarkStatus", BenchmarkStatus),
    ]
    for ts_type, py_enum in enum_pairs:
        ts_values = _extract_ts_union_literals(ts_source, ts_type)
        py_values = {str(member.value) for member in py_enum}
        assert ts_values == py_values, f"Enum mismatch for {ts_type}"
