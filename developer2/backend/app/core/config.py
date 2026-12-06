"""Environment-backed settings for TrailGuard Developer 2 backend."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEV2_BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEV2_ROOT = DEV2_BACKEND_ROOT.parent
REPO_ROOT = DEV2_ROOT.parent
DEFAULT_CONTRACTS_DIR = REPO_ROOT / "contracts"
DEFAULT_DB_PATH = DEV2_BACKEND_ROOT / "trailguard_dev2.db"
DEFAULT_FIXTURES_DIR = DEV2_ROOT / "fixtures"
DEFAULT_REPORTS_DIR = DEFAULT_FIXTURES_DIR / "reports"
DEFAULT_EVENTS_FIXTURE_PATH = DEFAULT_FIXTURES_DIR / "generated" / "events.jsonl"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env files."""

    model_config = SettingsConfigDict(
        env_file=(
            str(REPO_ROOT / ".env"),
            str(DEV2_BACKEND_ROOT / ".env"),
        ),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        env_prefix="DEV2_",
    )

    app_name: str = "TrailGuard Developer 2"
    app_env: str = "development"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"

    backend_host: str = "127.0.0.1"
    backend_port: int = Field(default=8002, ge=1, le=65535)

    database_url: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    contracts_dir: Path = DEFAULT_CONTRACTS_DIR
    fixtures_dir: Path = DEFAULT_FIXTURES_DIR
    reports_dir: Path = DEFAULT_REPORTS_DIR
    events_fixture_path: Path = DEFAULT_EVENTS_FIXTURE_PATH
    signals_fixture_path: Path | None = None

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:3002",
            "http://127.0.0.1:3002",
        ]
    )
    log_level: str = "INFO"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def resolve_relative_sqlite_url(cls, value: str) -> str:
        prefix = "sqlite:///./"
        if isinstance(value, str) and value.startswith(prefix):
            rel_path = value[len(prefix) :]
            return f"sqlite:///{(DEV2_BACKEND_ROOT / rel_path).as_posix()}"
        return value

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in valid_levels:
            raise ValueError(
                f"DEV2_LOG_LEVEL must be one of {sorted(valid_levels)}, got '{value}'."
            )
        return normalized


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Developer 2 application settings instance."""
    return Settings()
