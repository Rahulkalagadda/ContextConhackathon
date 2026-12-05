"""End-to-end API tests for Phase 2 intelligence, agents, memory, correlation, and scoring."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.core.config import DEFAULT_FIXTURES_DIR, Settings
from app.main import create_app


def test_openapi_documents_all_phase2_endpoints(test_client: TestClient) -> None:
    res = test_client.get("/openapi.json")
    assert res.status_code == 200
    paths = res.json()["paths"]

    required_phase2_paths = (
        "/api/v1/agents",
        "/api/v1/agents/login",
        "/api/v1/agents/device",
        "/api/v1/agents/login/analyze",
        "/api/v1/agents/device/analyze",
        "/api/v1/correlation/analyze",
        "/api/v1/verification/verify",
        "/api/v1/risk/score",
        "/api/v1/memory/raw-signals",
        "/api/v1/memory/confirmed-patterns",
        "/api/v1/intelligence/summary",
    )
    for path in required_phase2_paths:
        assert path in paths, f"Missing OpenAPI path: {path}"


def test_agent_summary_and_end_to_end_pipeline(test_client: TestClient) -> None:
    # 1. Verify initial agent statuses distinguish Dev 1 operational vs Dev 2 placeholders.
    agents_res = test_client.get("/api/v1/agents")
    assert agents_res.status_code == 200
    agents = {item["agent_id"]: item for item in agents_res.json()["agents"]}
    assert agents["login_agent"]["operational"] is True
    assert agents["device_agent"]["operational"] is True
    assert agents["transaction_agent"]["operational"] is False
    assert agents["transaction_agent"]["status"] == "placeholder_dev2"
    assert agents["support_agent"]["operational"] is False

    assert test_client.get("/api/v1/agents/login").status_code == 200
    assert test_client.get("/api/v1/agents/device").status_code == 200

    # 2. Load synthetic suspicious ATO scenario and run Login + Device Agents.
    scenarios = json.loads(
        (DEFAULT_FIXTURES_DIR / "agent_scenarios.json").read_text(encoding="utf-8")
    )
    ato = scenarios["suspicious_ato_sequence"]

    login_res = test_client.post(
        "/api/v1/agents/login/analyze",
        json={
            "events": ato["events"],
            "history_events": ato["history_events"],
            "persist": True,
            "write_to_raw_memory": True,
        },
    )
    assert login_res.status_code == 200
    login_body = login_res.json()
    assert login_body["events_analyzed"] == 4
    login_signals = login_body["signals_generated"]
    assert len(login_signals) >= 3
    assert login_body["raw_memory_records_written"] == len(login_signals)

    device_res = test_client.post(
        "/api/v1/agents/device/analyze",
        json={
            "events": ato["events"],
            "history_events": ato["history_events"],
            "persist": True,
            "write_to_raw_memory": True,
        },
    )
    assert device_res.status_code == 200
    device_signals = device_res.json()["signals_generated"]
    assert len(device_signals) >= 1

    all_new_signal_ids = [
        sig["signal_id"] for sig in (*login_signals, *device_signals)
    ]

    # 3. Correlate generated signals.
    corr_res = test_client.post(
        "/api/v1/correlation/analyze",
        json={"signal_ids": all_new_signal_ids, "window_minutes": 60, "persist": True},
    )
    assert corr_res.status_code == 200
    candidates = corr_res.json()["result"]["candidates"]
    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate["verification_status"] == "unverified"

    # 4. Verify correlated candidate -> creates new confirmed pattern with provenance.
    verify_res = test_client.post(
        "/api/v1/verification/verify",
        json={"correlation_id": candidate["correlation_id"], "persist": True},
    )
    assert verify_res.status_code == 200
    verify_body = verify_res.json()
    assert verify_body["outcome"] == "verified"
    assert verify_body["created_new_pattern"] is True
    assert verify_body["confirmed_pattern"] is not None
    created_pat_id = verify_body["confirmed_pattern"]["pattern_id"]

    # Re-running verification is idempotent (no duplicate pattern).
    verify_again = test_client.post(
        "/api/v1/verification/verify",
        json={"correlation_id": candidate["correlation_id"], "persist": True},
    )
    assert verify_again.status_code == 200
    assert verify_again.json()["created_new_pattern"] is False

    # 5. Deterministic risk scoring over the correlated signals.
    score_res = test_client.post(
        "/api/v1/risk/score",
        json={
            "signal_ids": candidate["source_signal_ids"],
            "correlation_id": candidate["correlation_id"],
            "persist": True,
        },
    )
    assert score_res.status_code == 200
    score_body = score_res.json()
    assert score_body["risk_band"] in {"high", "critical"}
    assert score_body["risk_score"] >= 50.0
    assert len(score_body["reason_codes"]) >= 2

    # 6. Memory datapack endpoints return both raw signals and verified confirmed patterns.
    raw_res = test_client.get("/api/v1/memory/raw-signals?account_id=acct_ato_100")
    assert raw_res.status_code == 200
    assert raw_res.json()["total"] >= 3
    assert all(item["status"] == "provisional" for item in raw_res.json()["items"])

    pat_res = test_client.get("/api/v1/memory/confirmed-patterns?account_id=acct_ato_100")
    assert pat_res.status_code == 200
    assert any(item["pattern_id"] == created_pat_id for item in pat_res.json()["items"])

    # 7. Command Centre intelligence summary aggregates all telemetry.
    summary_res = test_client.get("/api/v1/intelligence/summary")
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["events_processed"] >= 9
    assert summary["generated_signals"] >= 8
    assert summary["verified_patterns"] >= 2
    assert summary["memory_provider"]["provider"] == "mock"


def test_memory_post_endpoints_and_error_cases(test_client: TestClient) -> None:
    # Sensitive evidence key is rejected with 422.
    bad_raw = test_client.post(
        "/api/v1/memory/raw-signals",
        json={
            "memory_id": "mem_api_bad",
            "signal_id": "sig_api_bad",
            "account_id": "acct_1",
            "agent_id": "login_agent",
            "signal_type": "test",
            "severity": "low",
            "confidence": 0.5,
            "evidence": [
                {
                    "key": "api_key",
                    "value": "secret",
                    "description": "must reject",
                }
            ],
            "related_entities": [],
            "observed_at": "2026-12-05T10:00:00Z",
            "source_event_ids": ["evt_1"],
        },
    )
    assert bad_raw.status_code == 422

    # Unknown signal_id on risk/score returns 404.
    missing_sig = test_client.post(
        "/api/v1/risk/score",
        json={"signal_ids": ["sig_does_not_exist"]},
    )
    assert missing_sig.status_code == 404

    # Missing body identifiers on risk/score and verification returns 422.
    assert test_client.post("/api/v1/risk/score", json={}).status_code == 422
    assert test_client.post("/api/v1/verification/verify", json={}).status_code == 422


def test_strict_meko_missing_credentials_returns_503_without_leaking_secrets(
    tmp_path,
    monkeypatch,
) -> None:
    from sqlalchemy.orm import sessionmaker

    import app.main as main_module
    from app.core.database import build_engine, get_db, init_db

    db_file = tmp_path / "strict_meko.db"
    engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    monkeypatch.setattr(main_module, "init_db", lambda: init_db(engine))
    monkeypatch.setattr(main_module, "get_session_factory", lambda: factory)

    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        auto_seed_fixtures=False,
        memory_provider="meko",
        memory_fallback_to_mock=False,
        meko_enabled=True,
        meko_base_url="",
        meko_api_key="",
    )
    app = create_app(settings_override=settings)

    def _override_db():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as client:
        res = client.get("/api/v1/memory/raw-signals")
        assert res.status_code == 503
        assert res.json()["error_code"] == "memory_provider_unavailable"
    engine.dispose()
