"""Backend health, OpenAPI, persistence, seeding, and v1 fixture endpoint tests."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import DEFAULT_FIXTURES_DIR, Settings
from app.core.database import build_engine, get_db, init_db
from app.main import create_app
from app.repositories.contracts import RepositoryRegistry
from app.services.seed import seed_database


def test_health_endpoint_works_without_meko_credentials(test_client: TestClient) -> None:
    response = test_client.get("/health")
    assert response.status_code == 200
    assert "X-Request-ID" in response.headers

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == {"status": "connected", "driver": "sqlite"}
    assert payload["meko_integration"] == {
        "enabled": False,
        "required": False,
        "status": "disabled_phase1",
    }


def test_openapi_and_swagger_docs_load(test_client: TestClient) -> None:
    docs_res = test_client.get("/docs")
    assert docs_res.status_code == 200

    schema_res = test_client.get("/openapi.json")
    assert schema_res.status_code == 200
    paths = schema_res.json()["paths"]

    for required_path in (
        "/health",
        "/api/v1/events",
        "/api/v1/signals",
        "/api/v1/investigations",
        "/api/v1/audits",
        "/api/v1/benchmarks",
        "/api/v1/memory",
    ):
        assert required_path in paths


def test_v1_fixture_endpoints_return_seeded_records(test_client: TestClient) -> None:
    expected_counts = {
        "/api/v1/events": 5,
        "/api/v1/signals": 4,
        "/api/v1/investigations": 3,
        "/api/v1/audits": 2,
        "/api/v1/benchmarks": 3,
    }
    for path, count in expected_counts.items():
        res = test_client.get(path)
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == count
        assert len(body["items"]) == count
        assert body["api_version"] == "v1"
        assert body["source"] == "sqlite_fixture_store"


def test_v1_account_id_filtering(test_client: TestClient) -> None:
    res = test_client.get("/api/v1/events?account_id=acct_fixture_101")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 3
    assert all(item["account_id"] == "acct_fixture_101" for item in body["items"])


def test_v1_memory_endpoint_returns_both_categories(test_client: TestClient) -> None:
    res = test_client.get("/api/v1/memory")
    assert res.status_code == 200
    body = res.json()
    assert body["meko_connected"] is False
    assert "SentinelX-Raw-Signals" in body["categories"]
    assert "SentinelX-Confirmed-Patterns" in body["categories"]
    assert len(body["categories"]["SentinelX-Raw-Signals"]) == 3
    assert len(body["categories"]["SentinelX-Confirmed-Patterns"]) == 2


def test_cors_allows_dev1_frontend_origin(test_client: TestClient) -> None:
    res = test_client.get(
        "/health",
        headers={"Origin": "http://localhost:3001"},
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://localhost:3001"


def test_seed_database_is_idempotent(db_session: Session) -> None:
    first = seed_database(db_session, DEFAULT_FIXTURES_DIR, only_if_empty=False)
    assert first.skipped_existing is False
    assert first.events == 5

    second = seed_database(db_session, DEFAULT_FIXTURES_DIR, only_if_empty=False)
    assert second.skipped_existing is False
    assert second.events == 5

    third = seed_database(db_session, DEFAULT_FIXTURES_DIR, only_if_empty=True)
    assert third.skipped_existing is True

    registry = RepositoryRegistry(db_session)
    assert registry.events.count() == 5
    assert registry.signals.count() == 4
    assert registry.investigations.count() == 3
    assert registry.audits.count() == 2
    assert registry.benchmarks.count() == 3

    event = registry.events.get_by_id("evt_fixture_001")
    assert event is not None
    assert event.account_id == "acct_fixture_101"
    assert registry.events.get_by_id("evt_nonexistent") is None


def test_empty_database_and_error_envelope(
    tmp_path: Path,
    monkeypatch,
) -> None:
    db_file = tmp_path / "empty.db"
    engine: Engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    import app.main as main_module

    monkeypatch.setattr(main_module, "init_db", lambda: init_db(engine))
    monkeypatch.setattr(main_module, "get_session_factory", lambda: factory)

    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        auto_seed_fixtures=False,
        meko_enabled=False,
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
        events_res = client.get("/api/v1/events")
        assert events_res.status_code == 200
        assert events_res.json()["items"] == []
        assert events_res.json()["total"] == 0

        not_found = client.get("/api/v1/does-not-exist")
        assert not_found.status_code == 404
        err = not_found.json()
        assert err["error_code"] == "http_error"
        assert "timestamp" in err

    engine.dispose()
