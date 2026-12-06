"""API and service integration tests for append-only Decision Audit endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.api.routes.investigations import get_evidence_provider
from app.core.config import Settings
from app.main import create_app
from app.schemas.contracts import EventContract, SignalContract
from app.schemas.schema_validator import validate_against_contract_schema
from app.services.evidence_service import InMemoryEvidenceProvider


def _make_audit(
    trace_id: str = "trace_api_001",
    *,
    rule_version: str = "dev2-audit-v1.0",
    recommendation: str = "step_up_mfa",
    created_at: str = "2026-12-05T10:00:00Z",
    event_ids: list[str] | None = None,
    signal_ids: list[str] | None = None,
    memory_refs: list[dict[str, str]] | None = None,
    score_components: dict[str, float] | None = None,
) -> dict[str, Any]:
    return {
        "trace_id": trace_id,
        "event_ids": event_ids if event_ids is not None else ["evt_001"],
        "signal_ids": signal_ids if signal_ids is not None else ["sig_001"],
        "memory_refs": memory_refs
        if memory_refs is not None
        else [
            {
                "namespace": "SentinelX-Confirmed-Patterns",
                "memory_id": "pat_001",
                "summary": "Confirmed cross-account takeover indicator.",
            }
        ],
        "score_components": (
            score_components if score_components is not None else {"tx_amount": 32.0}
        ),
        "rule_version": rule_version,
        "recommendation": recommendation,
        "created_at": created_at,
    }


def test_audit_create_get_duplicate_validation_and_immutability(client: TestClient) -> None:
    payload = _make_audit("trace_crud_01")
    resp = client.post("/api/v1/audits", json=payload)
    assert resp.status_code == 201
    created = resp.json()
    assert created == payload
    assert "persisted_at" not in created
    validate_against_contract_schema("audit", created)

    # Duplicate trace_id returns 409
    dup_resp = client.post("/api/v1/audits", json=payload)
    assert dup_resp.status_code == 409

    # Get by trace_id & missing 404
    get_resp = client.get("/api/v1/audits/trace_crud_01")
    assert get_resp.status_code == 200
    assert get_resp.json() == payload

    assert client.get("/api/v1/audits/trace_missing").status_code == 404

    # Immutability: PUT, PATCH, DELETE must not be allowed
    assert client.put("/api/v1/audits/trace_crud_01", json=payload).status_code == 405
    assert client.patch("/api/v1/audits/trace_crud_01", json=payload).status_code == 405
    assert client.delete("/api/v1/audits/trace_crud_01").status_code == 405

    # Invalid payloads rejected
    bad_ns = _make_audit(
        "trace_bad_ns",
        memory_refs=[{"namespace": "Invalid-Pack", "memory_id": "m1", "summary": "bad"}],
    )
    assert client.post("/api/v1/audits", json=bad_ns).status_code == 422

    bad_comp = _make_audit("trace_bad_comp", score_components={"neg": -5.0})
    assert client.post("/api/v1/audits", json=bad_comp).status_code == 422

    bad_extra = {**_make_audit("trace_bad_extra"), "is_attack": True}
    assert client.post("/api/v1/audits", json=bad_extra).status_code == 422


def test_audit_list_filters_date_range_and_pagination(client: TestClient) -> None:
    records = [
        _make_audit(
            "trace_01",
            rule_version="v1.0",
            recommendation="monitor",
            created_at="2026-12-05T08:00:00Z",
        ),
        _make_audit(
            "trace_02",
            rule_version="v2.0",
            recommendation="step_up_mfa",
            created_at="2026-12-05T10:00:00.500Z",
        ),
        _make_audit(
            "trace_03",
            rule_version="v2.0",
            recommendation="step_up_mfa",
            created_at="2026-12-05T11:00:00Z",
        ),
        _make_audit(
            "trace_04",
            rule_version="v2.0",
            recommendation="temporary_lock",
            created_at="2026-12-05T14:00:00Z",
        ),
    ]
    for rec in records:
        assert client.post("/api/v1/audits", json=rec).status_code == 201

    # Combined filters + date range (verifies microsecond timestamp vs whole-second boundary)
    filtered = client.get(
        "/api/v1/audits",
        params={
            "rule_version": "v2.0",
            "recommendation": "step_up_mfa",
            "created_from": "2026-12-05T10:00:00Z",
            "created_to": "2026-12-05T12:00:00Z",
            "limit": 1,
            "offset": 1,
        },
    )
    assert filtered.status_code == 200
    body = filtered.json()
    assert body["total"] == 2
    assert body["source"] == "database"
    assert body["api_version"] == "v1"
    assert [a["trace_id"] for a in body["items"]] == ["trace_03"]

    # Invalid date range and invalid timestamp rejected
    bad_range = client.get(
        "/api/v1/audits",
        params={
            "created_from": "2026-12-05T15:00:00Z",
            "created_to": "2026-12-05T10:00:00Z",
        },
    )
    assert bad_range.status_code == 422

    bad_date = client.get("/api/v1/audits", params={"created_from": "2026-12-05T10:00:00"})
    assert bad_date.status_code == 422


def test_audit_detail_evidence_resolution_and_unavailable_source(tmp_path: Path) -> None:
    db_path = tmp_path / "detail_audit.db"
    settings = Settings(app_env="testing", database_url=f"sqlite:///{db_path.as_posix()}")
    app = create_app(settings_override=settings)

    evt = EventContract.model_validate(
        {
            "event_id": "evt_aud_1",
            "account_id": "acct_aud_1",
            "event_type": "support_ticket",
            "event_timestamp": "2026-12-05T09:00:00Z",
            "channel": "support_portal",
            "device_id": "dev_aud_1",
            "ip_address": "203.0.113.10",
            "attributes": {"bypass_mfa_requested": True},
        }
    )
    sig = SignalContract.model_validate(
        {
            "signal_id": "sig_aud_1",
            "agent_id": "support_agent",
            "account_id": "acct_aud_1",
            "event_id": "evt_aud_1",
            "signal_type": "support_social_engineering_indicators",
            "severity": "high",
            "confidence": 0.85,
            "observed_at": "2026-12-05T09:00:00Z",
            "evidence": [
                {"key": "indicators", "value": "bypass_mfa_requested", "description": "SE"}
            ],
            "related_entities": [
                {
                    "entity_type": "account",
                    "entity_id": "acct_aud_1",
                    "relationship": "target_account",
                }
            ],
            "recommended_action": "escalate_review",
        }
    )

    provider = InMemoryEvidenceProvider(
        events=[evt],
        signals=[sig],
        events_available=True,
        signals_available=True,
        source="audit_test_provider",
    )
    app.dependency_overrides[get_evidence_provider] = lambda: provider

    with TestClient(app) as c:
        assert c.get("/api/v1/audits/trace_missing/detail").status_code == 404

        audit_payload = _make_audit(
            "trace_det_01",
            event_ids=["evt_aud_1", "evt_aud_missing"],
            signal_ids=["sig_aud_1", "sig_aud_missing"],
        )
        assert c.post("/api/v1/audits", json=audit_payload).status_code == 201

        detail_resp = c.get("/api/v1/audits/trace_det_01/detail")
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert detail["audit"]["trace_id"] == "trace_det_01"
        assert [e["event_id"] for e in detail["evidence"]["events"]] == ["evt_aud_1"]
        assert [s["signal_id"] for s in detail["evidence"]["signals"]] == ["sig_aud_1"]
        assert detail["unresolved_event_ids"] == ["evt_aud_missing"]
        assert detail["unresolved_signal_ids"] == ["sig_aud_missing"]
        assert detail["evidence_source"] == "audit_test_provider"
        assert detail["evidence_availability"]["resolution_status"] == "partial"

        # Unavailable provider does not fabricate evidence
        app.dependency_overrides[get_evidence_provider] = lambda: InMemoryEvidenceProvider(
            events_available=False,
            signals_available=False,
            source="unavailable",
        )
        unavail = c.get("/api/v1/audits/trace_det_01/detail").json()
        assert unavail["evidence"] == {"events": [], "signals": []}
        assert unavail["unresolved_event_ids"] == ["evt_aud_1", "evt_aud_missing"]
        assert unavail["unresolved_signal_ids"] == ["sig_aud_1", "sig_aud_missing"]
        assert unavail["evidence_availability"]["resolution_status"] == "source_unavailable"
