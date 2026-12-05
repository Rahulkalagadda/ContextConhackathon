"""Environment-backed settings for SentinelX Phase 1 & Phase 2 backend."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent
DEFAULT_FIXTURES_DIR = BACKEND_ROOT / "fixtures"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(BACKEND_ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "SentinelX"
    app_env: str = "development"
    app_version: str = "0.2.0"
    api_v1_prefix: str = "/api/v1"

    backend_host: str = "127.0.0.1"
    backend_port: int = Field(default=8001, ge=1, le=65535)

    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'sentinelx_dev1.db').as_posix()}"
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:3001",
            "http://127.0.0.1:3001",
        ]
    )
    log_level: str = "INFO"
    auto_seed_fixtures: bool = True
    fixtures_dir: Path = DEFAULT_FIXTURES_DIR

    # Collective memory provider configuration (defaults safely to mock locally)
    memory_provider: Literal["mock", "meko"] = "mock"
    memory_fallback_to_mock: bool = True
    meko_enabled: bool = False
    meko_base_url: str = ""
    meko_api_key: str = ""
    meko_raw_signals_datapack: str = "SentinelX-Raw-Signals"
    meko_confirmed_patterns_datapack: str = "SentinelX-Confirmed-Patterns"
    meko_timeout_seconds: float = Field(default=5.0, gt=0.0, le=60.0)

    # Configurable Developer 1 agent & correlation thresholds
    login_failed_threshold: int = Field(default=3, ge=2, le=20)
    login_failed_window_minutes: int = Field(default=15, ge=1, le=1440)
    login_geo_window_minutes: int = Field(default=120, ge=1, le=1440)
    device_multi_account_threshold: int = Field(default=2, ge=2, le=50)
    device_rapid_change_threshold: int = Field(default=2, ge=2, le=20)
    device_rapid_change_window_minutes: int = Field(default=30, ge=1, le=1440)
    correlation_window_minutes: int = Field(default=60, ge=1, le=1440)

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
            return f"sqlite:///{(BACKEND_ROOT / rel_path).as_posix()}"
        return value

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in valid_levels:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(valid_levels)}, got '{value}'.")
        return normalized


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
