"""Isolated Meko collective memory adapter behind the MemoryAdapter abstraction.

Because the Meko SDK and API endpoint specifications are not present in this
local environment, this module validates required configuration and cleanly
reports missing integration requirements without inventing Meko HTTP paths
or hardcoding credentials.
"""

from __future__ import annotations

import importlib.util

from app.core.config import Settings
from app.memory.adapter import MekoConfigurationError, MemoryAdapter
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    ConfirmedPatternQuery,
    MemoryProviderHealth,
    RawSignalMemoryRecord,
    RawSignalQuery,
)


def detect_meko_missing_requirements(settings: Settings) -> list[str]:
    """Identify missing SDK or environment configuration needed for live Meko calls."""
    missing: list[str] = []
    if importlib.util.find_spec("meko") is None:
        missing.append("Python `meko` SDK package not installed")
    if not settings.meko_base_url.strip():
        missing.append("MEKO_BASE_URL environment variable not set")
    if not settings.meko_api_key.strip():
        missing.append("MEKO_API_KEY environment variable not set")
    return missing


class MekoMemoryAdapter(MemoryAdapter):
    """Meko collective memory adapter isolated behind `MemoryAdapter`."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._raw_datapack = settings.meko_raw_signals_datapack
        self._patterns_datapack = settings.meko_confirmed_patterns_datapack

    def _require_configured(self) -> None:
        missing = detect_meko_missing_requirements(self._settings)
        if missing:
            raise MekoConfigurationError(
                "Meko memory adapter is not ready: " + "; ".join(missing)
            )
        raise MekoConfigurationError(
            "Live Meko SDK client transport is not yet wired pending verified "
            "Meko endpoint/SDK contract details."
        )

    def search_raw_signals(
        self, query: RawSignalQuery
    ) -> list[RawSignalMemoryRecord]:
        self._require_configured()
        return []

    def write_raw_signal(
        self, record: RawSignalMemoryRecord
    ) -> RawSignalMemoryRecord:
        self._require_configured()
        return record

    def search_confirmed_patterns(
        self, query: ConfirmedPatternQuery
    ) -> list[ConfirmedPatternMemoryRecord]:
        self._require_configured()
        return []

    def write_confirmed_pattern(
        self, record: ConfirmedPatternMemoryRecord
    ) -> ConfirmedPatternMemoryRecord:
        self._require_configured()
        return record

    def health_check(self) -> MemoryProviderHealth:
        missing = detect_meko_missing_requirements(self._settings)
        return MemoryProviderHealth(
            provider="meko",
            requested_provider="meko",
            fallback_active=False,
            configured=len(missing) == 0,
            status="not_configured" if missing else "ready",
            datapacks=[self._raw_datapack, self._patterns_datapack],
            missing_requirements=missing,
            detail=(
                "Meko provider selected, but required SDK/credentials are missing."
                if missing
                else "Meko configuration variables present; awaiting SDK client binding."
            ),
        )
