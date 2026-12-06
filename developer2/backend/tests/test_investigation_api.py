"""API and service integration tests for Investigation Workspace endpoints."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.api.routes.investigations import get_evidence_provider
from app.core.config import Settings
from app.main import create_app
from app.schemas.contracts import EventContract, InvestigationContract, SignalContract
from app.schemas.schema_validator import validate_against_contract_schema
from app.services.evidence_service import InMemoryEvidenceProvider, LocalFixtureEvidenceProvider


def _make_inv(
    inv_id: str = "inv_api_001",
    *,
    account_id: str = "acct_001",
    risk_score: float = 72.5,
    risk_band: str = "high",
    status: str = "open",
    recommendation: str = "step_up_mfa",
    timeline: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "investigation_id": inv_id,
        "account_id": account_id,
        "risk_score": risk_score,
        "risk_band": risk_band,
        "status": status,
        "timeline": timeline
        if timeline is not None
        else [
            {
                "timestamp": "2026-12-05T10:00:00Z",
                "actor": "transaction_agent",
                "event_summary": "Flagged transfer to new beneficiary.",
                "ref_id": "evt_001",
            }
        ],
        "recommendation": recommendation,
    }


def _sample_event(event_id: str = "evt_001", account_id: str = "acct_001") -> EventContract:
    return EventContract.model_validate(
        {
            "event_id": event_id,
            "account_id": account_id,
            "event_type": "transaction_initiated",
            "event_timestamp": "2026-12-05T10:00:00Z",
            "channel": "web",
            "device_id": "dev_shared_01",
            "ip_address": "198.51.100.42",
            "attributes": {"amount": 3200.0, "currency": "USD"},
        }
    )


def _sample_signal(signal_id: str = "sig_001", account_id: str = "acct_001") -> SignalContract:
    return SignalContract.model_validate(
        {
            "signal_id": signal_id,
            "agent_id": "transaction_agent",
            "account_id": account_id,
            "event_id": "evt_001",
            "signal_type": "transaction_unusual_amount",
            "severity": "high",
            "confidence": 0.88,
            "observed_at": "2026-12-05T10:00:01Z",
            "evidence": [
                {"key": "amount", "value": 3200.0, "description": "Above threshold."}
            ],
            "related_entities": [
                {
                    "entity_type": "account",
                    "entity_id": account_id,
                    "relationship": "target_account",
                },
                {
                    "entity_type": "device",
                    "entity_id": "dev_shared_01",
                    "relationship": "event_device",
                },
                {"entity_type": "ticket", "entity_id": "tkt_900", "relationship": "support_ticket"},
            ],
            "recommended_action": "step_up_mfa",
        }
    )


def test_investigation_crud_duplicate_and_validation(client: TestClient) -> None:
    payload = _make_inv("inv_crud_01")
    create_resp = client.post("/api/v1/investigations", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created == payload
    assert "persisted_at" not in created
    assert "updated_at" not in created
    validate_against_contract_schema("investigation", created)

    # Duplicate creation returns 409
    dup_resp = client.post("/api/v1/investigations", json=payload)
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error_code"] == "http_error"

    # Retrieve existing & missing
    get_resp = client.get("/api/v1/investigations/inv_crud_01")
    assert get_resp.status_code == 200
    assert get_resp.json() == payload

    missing_resp = client.get("/api/v1/investigations/inv_missing")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error_code"] == "http_error"

    # Full replacement PUT
    updated = _make_inv(
        "inv_crud_01",
        risk_score=91.0,
        risk_band="critical",
        status="escalated",
        recommendation="temporary_lock",
        timeline=[
            *payload["timeline"],
            {
                "timestamp": "2026-12-05T10:05:00Z",
                "actor": "support_agent",
                "event_summary": "Escalated after MFA bypass attempt.",
                "ref_id": "sig_001",
            },
        ],
    )
    put_resp = client.put("/api/v1/investigations/inv_crud_01", json=updated)
    assert put_resp.status_code == 200
    assert put_resp.json() == updated
    validate_against_contract_schema("investigation", put_resp.json())

    # PUT mismatch & missing
    mismatch_resp = client.put("/api/v1/investigations/inv_other", json=updated)
    assert mismatch_resp.status_code == 422

    missing_put = client.put(
        "/api/v1/investigations/inv_missing",
        json=_make_inv("inv_missing"),
    )
    assert missing_put.status_code == 404

    # DELETE not exposed
    assert client.delete("/api/v1/investigations/inv_crud_01").status_code == 405

    # Unknown field & invalid contract rejection
    bad_extra = {**payload, "unexpected": True}
    assert client.post("/api/v1/investigations", json=bad_extra).status_code == 422
    bad_score = {**payload, "investigation_id": "inv_bad", "risk_score": 105.0}
    assert client.post("/api/v1/investigations", json=bad_score).status_code == 422


def test_investigation_list_filtering_and_pagination(client: TestClient) -> None:
    fixtures = [
        _make_inv("inv_01", account_id="acct_a", risk_band="low", status="open", risk_score=15.0),
        _make_inv(
            "inv_02", account_id="acct_a", risk_band="high", status="escalated", risk_score=70.0
        ),
        _make_inv(
            "inv_03", account_id="acct_a", risk_band="high", status="escalated", risk_score=74.0
        ),
        _make_inv(
            "inv_04", account_id="acct_b", risk_band="high", status="escalated", risk_score=65.0
        ),
    ]
    for item in fixtures:
        assert client.post("/api/v1/investigations", json=item).status_code == 201

    all_resp = client.get("/api/v1/investigations")
    assert all_resp.status_code == 200
    all_body = all_resp.json()
    assert all_body["total"] == 4
    assert all_body["source"] == "database"
    assert all_body["api_version"] == "v1"
    assert [i["investigation_id"] for i in all_body["items"]] == [
        "inv_01",
        "inv_02",
        "inv_03",
        "inv_04",
    ]

    # Combined filters + pagination preserves filtered total
    filtered = client.get(
        "/api/v1/investigations",
        params={
            "account_id": "acct_a",
            "status": "escalated",
            "risk_band": "high",
            "limit": 1,
            "offset": 1,
        },
    )
    assert filtered.status_code == 200
    f_body = filtered.json()
    assert f_body["total"] == 2
    assert len(f_body["items"]) == 1
    assert f_body["items"][0]["investigation_id"] == "inv_03"

    # Pagination bounds enforced
    assert client.get("/api/v1/investigations", params={"limit": 101}).status_code == 422
    assert client.get("/api/v1/investigations", params={"offset": -1}).status_code == 422


def test_investigation_detail_resolution_deduplication_and_unavailable_source(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "detail_inv.db"
    settings = Settings(app_env="testing", database_url=f"sqlite:///{db_path.as_posix()}")
    app = create_app(settings_override=settings)

    evt = _sample_event("evt_001", "acct_001")
    sig = _sample_signal("sig_001", "acct_001")
    provider = InMemoryEvidenceProvider(
        events=[evt],
        signals=[sig],
        events_available=True,
        signals_available=True,
        source="test_in_memory",
    )
    app.dependency_overrides[get_evidence_provider] = lambda: provider

    with TestClient(app) as c:
        assert c.get("/api/v1/investigations/inv_nope/detail").status_code == 404

        inv = _make_inv(
            "inv_det_01",
            timeline=[
                {
                    "timestamp": "2026-12-05T10:00:00Z",
                    "actor": "transaction_agent",
                    "event_summary": "Event observed",
                    "ref_id": "evt_001",
                },
                {
                    "timestamp": "2026-12-05T10:00:01Z",
                    "actor": "transaction_agent",
                    "event_summary": "Signal emitted",
                    "ref_id": "sig_001",
                },
                {
                    "timestamp": "2026-12-05T10:00:02Z",
                    "actor": "analyst",
                    "event_summary": "Unknown external reference",
                    "ref_id": "ref_unknown_999",
                },
            ],
        )
        assert c.post("/api/v1/investigations", json=inv).status_code == 201

        detail_resp = c.get("/api/v1/investigations/inv_det_01/detail")
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert detail["investigation"]["investigation_id"] == "inv_det_01"
        assert [e["event_id"] for e in detail["evidence"]["events"]] == ["evt_001"]
        assert [s["signal_id"] for s in detail["evidence"]["signals"]] == ["sig_001"]
        assert detail["unresolved_refs"] == ["ref_unknown_999"]
        assert detail["evidence_source"] == "test_in_memory"
        assert detail["evidence_availability"]["resolution_status"] == "partial"

        # Account + device deduplicated across both evt_001 and sig_001
        entity_map = {
            (e["entity_type"], e["entity_id"], e["relationship"]): e["provenance_ref_ids"]
            for e in detail["linked_entities"]
        }
        assert entity_map[("account", "acct_001", "target_account")] == ["evt_001", "sig_001"]
        assert entity_map[("device", "dev_shared_01", "event_device")] == ["evt_001", "sig_001"]
        assert entity_map[("ip_address", "198.51.100.42", "source_ip")] == ["evt_001"]
        assert entity_map[("ticket", "tkt_900", "support_ticket")] == ["sig_001"]

        # Unavailable provider must report source_unavailable honestly
        app.dependency_overrides[get_evidence_provider] = lambda: InMemoryEvidenceProvider(
            events_available=False,
            signals_available=False,
            source="unavailable_test",
        )
        unavail = c.get("/api/v1/investigations/inv_det_01/detail").json()
        assert unavail["evidence"] == {"events": [], "signals": []}
        assert unavail["linked_entities"] == []
        assert unavail["unresolved_refs"] == ["evt_001", "sig_001", "ref_unknown_999"]
        assert unavail["evidence_availability"]["resolution_status"] == "source_unavailable"
        assert unavail["evidence_availability"]["events_available"] is False
        assert unavail["evidence_availability"]["signals_available"] is False


def test_local_fixture_provider_reads_events_without_ground_truth_and_no_dev1(
    tmp_path: Path,
) -> None:
    events_file = tmp_path / "events.jsonl"
    evt = _sample_event("evt_local_1", "acct_local_1")
    events_file.write_text(json.dumps(evt.model_dump(mode="json")) + "\n", encoding="utf-8")

    # Even if ground_truth exists next to events.jsonl, provider never touches it
    gt_dir = tmp_path / "ground_truth"
    gt_dir.mkdir()
    (gt_dir / "ground_truth.json").write_text("{corrupt_should_never_be_read", encoding="utf-8")

    provider = LocalFixtureEvidenceProvider(events_path=events_file, signals_path=None)
    evt_res = provider.resolve_events(["evt_local_1", "evt_missing"])
    assert evt_res.available is True
    assert [e.event_id for e in evt_res.events] == ["evt_local_1"]
    assert evt_res.unresolved_ids == ["evt_missing"]

    sig_res = provider.resolve_signals(["sig_1"])
    assert sig_res.available is False
    assert sig_res.signals == []
    assert sig_res.unresolved_ids == ["sig_1"]

    # Static AST check: services and routes must not import generation/ground_truth
    app_dir = Path(__file__).resolve().parents[1] / "app"
    for rel in (
        "services/evidence_service.py",
        "services/investigation_service.py",
        "services/audit_service.py",
        "api/routes/investigations.py",
        "api/routes/audits.py",
    ):
        src = (app_dir / rel).read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "ground_truth" not in node.module
                assert "generation" not in node.module


def test_openapi_schema_documents_investigation_and_audit_routes(client: TestClient) -> None:
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]
    assert "/api/v1/investigations" in paths
    assert "/api/v1/investigations/{investigation_id}" in paths
    assert "/api/v1/investigations/{investigation_id}/detail" in paths
    assert "/api/v1/audits" in paths
    assert "/api/v1/audits/{trace_id}" in paths
    assert "/api/v1/audits/{trace_id}/detail" in paths
    # Verify immutability in OpenAPI
    assert "delete" not in paths["/api/v1/investigations/{investigation_id}"]
    assert "put" not in paths["/api/v1/audits/{trace_id}"]
    assert "patch" not in paths["/api/v1/audits/{trace_id}"]
    assert "delete" not in paths["/api/v1/audits/{trace_id}"]
    # Ensure InvestigationContract validation passes on sample
    InvestigationContract.model_validate(_make_inv())
