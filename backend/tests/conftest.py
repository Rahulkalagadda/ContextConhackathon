"""Pytest fixtures providing isolated temporary SQLite databases and test clients."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import DEFAULT_FIXTURES_DIR, Settings
from app.core.database import build_engine, get_db, init_db
from app.main import create_app


@pytest.fixture()
def temp_db_engine(tmp_path: Path) -> Generator[Engine, None, None]:
    db_file = tmp_path / "test_sentinelx.db"
    engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(temp_db_engine: Engine) -> Generator[Session, None, None]:
    factory = sessionmaker(
        bind=temp_db_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def test_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Create a FastAPI TestClient wired to an isolated temp SQLite database."""
    # Ensure Meko credentials are absent/disabled to verify Phase 1 independence.
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.delenv("MEKO_BASE_URL", raising=False)
    monkeypatch.setenv("MEKO_ENABLED", "false")

    db_file = tmp_path / "api_test.db"
    engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    test_settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        fixtures_dir=DEFAULT_FIXTURES_DIR,
        auto_seed_fixtures=True,
        meko_enabled=False,
        meko_base_url="",
        meko_api_key="",
    )

    import app.main as main_module

    monkeypatch.setattr(main_module, "init_db", lambda: init_db(engine))
    monkeypatch.setattr(main_module, "get_session_factory", lambda: factory)

    application = create_app(settings_override=test_settings)

    def _override_get_db() -> Generator[Session, None, None]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    application.dependency_overrides[get_db] = _override_get_db

    with TestClient(application) as client:
        yield client

    engine.dispose()
