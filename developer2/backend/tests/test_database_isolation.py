"""Database isolation tests verifying Developer 2 uses its own SQLite DB."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.core.config import REPO_ROOT, Settings
from app.core.database import build_engine, init_db
from app.main import create_app


def test_database_initializes_independently_and_never_touches_dev1(tmp_path: Path) -> None:
    dev1_db = REPO_ROOT / "backend" / "sentinelx_dev1.db"
    dev1_mtime_before = dev1_db.stat().st_mtime if dev1_db.exists() else None

    dev2_db = tmp_path / "trailguard_dev2.db"
    assert not dev2_db.exists()

    settings = Settings(
        app_env="testing",
        database_url=f"sqlite:///{dev2_db.as_posix()}",
        log_level="WARNING",
    )
    app = create_app(settings_override=settings)
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["database"]["database_path"] == "trailguard_dev2.db"

    assert dev2_db.exists()

    engine = build_engine(settings.database_url)
    try:
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        assert "dev2_service_metadata" in tables
        with engine.connect() as conn:
            val = conn.execute(
                text("SELECT value FROM dev2_service_metadata WHERE key = 'service_version'")
            ).scalar()
            assert val == settings.app_version
    finally:
        engine.dispose()

    # Confirm init_db also works standalone without FastAPI
    standalone_db = tmp_path / "standalone_dev2.db"
    standalone_engine = build_engine(f"sqlite:///{standalone_db.as_posix()}")
    try:
        init_db(standalone_engine)
        assert "dev2_service_metadata" in inspect(standalone_engine).get_table_names()
    finally:
        standalone_engine.dispose()

    dev1_mtime_after = dev1_db.stat().st_mtime if dev1_db.exists() else None
    assert dev1_mtime_before == dev1_mtime_after
