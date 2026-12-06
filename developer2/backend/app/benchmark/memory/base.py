"""Typed MemoryAdapter protocol for independent benchmark experimentation."""

from __future__ import annotations

from typing import Protocol

from app.benchmark.memory.models import MemoryQuery, MemoryRecord


class MemoryAdapter(Protocol):
    """Protocol implemented by local experiment memory stores."""

    @property
    def adapter_version(self) -> str: ...

    def write(self, record: MemoryRecord) -> bool:
        """Persist a grounded MemoryRecord; returns True if newly inserted."""
        ...

    def retrieve(
        self,
        query: MemoryQuery,
    ) -> tuple[list[MemoryRecord], dict[str, list[str]]]:
        """Deterministically retrieve matching records and match reasons per memory_id."""
        ...

    def reset(self) -> None:
        """Clear all experiment records from this isolated store."""
        ...

    def count(self) -> int:
        """Return total stored record count."""
        ...

    def list_records(self) -> list[MemoryRecord]:
        """List stored records in deterministic order."""
        ...
