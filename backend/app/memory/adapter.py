"""Abstract base interface for SentinelX collective memory providers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    ConfirmedPatternQuery,
    MemoryProviderHealth,
    RawSignalMemoryRecord,
    RawSignalQuery,
)


class MemoryAdapterError(RuntimeError):
    """Base error raised by collective memory adapters."""


class MekoConfigurationError(MemoryAdapterError):
    """Raised when Meko provider is invoked without required SDK or credentials."""


class MemoryAdapter(ABC):
    """Abstract collective memory interface for raw signals and confirmed patterns."""

    @abstractmethod
    def search_raw_signals(
        self, query: RawSignalQuery
    ) -> list[RawSignalMemoryRecord]:
        """Query provisional observations from `SentinelX-Raw-Signals`."""

    @abstractmethod
    def write_raw_signal(
        self, record: RawSignalMemoryRecord
    ) -> RawSignalMemoryRecord:
        """Persist a provisional observation to `SentinelX-Raw-Signals`."""

    @abstractmethod
    def search_confirmed_patterns(
        self, query: ConfirmedPatternQuery
    ) -> list[ConfirmedPatternMemoryRecord]:
        """Query verified patterns from `SentinelX-Confirmed-Patterns`."""

    @abstractmethod
    def write_confirmed_pattern(
        self, record: ConfirmedPatternMemoryRecord
    ) -> ConfirmedPatternMemoryRecord:
        """Persist a verified pattern to `SentinelX-Confirmed-Patterns`."""

    @abstractmethod
    def health_check(self) -> MemoryProviderHealth:
        """Report provider connectivity and configuration status without exposing secrets."""
