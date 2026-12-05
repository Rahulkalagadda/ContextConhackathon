"""Configuration-driven factory selecting Mock or Meko MemoryAdapter."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.memory.adapter import MemoryAdapter
from app.memory.meko_adapter import (
    MekoMemoryAdapter,
    detect_meko_missing_requirements,
)
from app.memory.mock_adapter import MockMemoryAdapter
from app.schemas.intelligence import MemoryProviderHealth


def resolve_memory_adapter(
    settings: Settings | None = None,
    session: Session | None = None,
) -> MemoryAdapter:
    """Return configured MemoryAdapter, defaulting safely to MockMemoryAdapter locally."""
    active_settings = settings or get_settings()

    if active_settings.memory_provider == "meko":
        missing = detect_meko_missing_requirements(active_settings)
        if not missing and active_settings.meko_enabled:
            return MekoMemoryAdapter(active_settings)
        if active_settings.memory_fallback_to_mock:
            return MockMemoryAdapter(
                session=session,
                fallback_active=True,
                requested_provider="meko",
                missing_requirements=missing,
            )
        return MekoMemoryAdapter(active_settings)

    return MockMemoryAdapter(
        session=session,
        fallback_active=False,
        requested_provider="mock",
    )


def inspect_memory_provider_health(
    settings: Settings | None = None,
    session: Session | None = None,
) -> MemoryProviderHealth:
    """Return non-sensitive health status for the active collective memory adapter."""
    return resolve_memory_adapter(settings=settings, session=session).health_check()
