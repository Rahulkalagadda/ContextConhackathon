"""Tests for Developer 2 backend startup, configuration, health, and API conventions."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings


def test_default_settings_target_port_8002_and_dev2_db() -> None:
    settings = Settings()
    assert settings.backend_port == 8002
    assert settings.database_url.endswith("/trailguard_dev2.db")
    assert "sentinelx_dev1.db" not in settings.database_url
    assert "http://localhost:3002" in settings.cors_origins
    assert settings.contracts_dir.exists()


def test_health_endpoint_returns_ok_and_contracts(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["workstream"] == "developer2"
    assert body["port"] == 8002
    assert body["database"]["status"] == "connected"
    assert body["database"]["driver"] == "sqlite"
    assert set(body["contracts_loaded"]) == {
        "event",
        "signal",
        "investigation",
        "audit",
        "benchmark",
    }
    assert body["timestamp"].endswith("Z")


def test_api_v1_info_and_request_id_header(client: TestClient) -> None:
    resp = client.get("/api/v1/info", headers={"X-Request-ID": "req-dev2-test-001"})
    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID") == "req-dev2-test-001"
    body = resp.json()
    assert body["workstream"] == "developer2"
    assert body["api_version"] == "v1"
    assert body["status"] == "foundation_ready"


def test_cors_allows_dev2_frontend_origin(client: TestClient) -> None:
    resp = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:3002",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3002"


def test_not_found_returns_standard_error_envelope(client: TestClient) -> None:
    resp = client.get("/api/v1/nonexistent")
    assert resp.status_code == 404
    body = resp.json()
    assert body["error_code"] == "http_error"
    assert "detail" in body
    assert body["timestamp"].endswith("Z")
