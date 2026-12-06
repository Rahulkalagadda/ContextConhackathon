"""Pytest fixtures for isolated TrailGuard Developer 2 backend tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture()
def isolated_settings(tmp_path: Path) -> Settings:
    db_path = tmp_path / "test_trailguard_dev2.db"
    return Settings(
        app_env="testing",
        database_url=f"sqlite:///{db_path.as_posix()}",
        log_level="WARNING",
    )


@pytest.fixture()
def client(isolated_settings: Settings) -> TestClient:
    app = create_app(settings_override=isolated_settings)
    with TestClient(app) as test_client:
        yield test_client
