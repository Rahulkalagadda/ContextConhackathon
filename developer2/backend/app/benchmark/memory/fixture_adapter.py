"""Trusted confirmed-patterns fixture adapter (never auto-promotes raw signals)."""

from __future__ import annotations

import json
from pathlib import Path

from app.benchmark.memory.models import MemoryRecord
from app.schemas.contracts import MemoryNamespace


class TrustedPatternFixtureAdapter:
    """Loads explicitly trusted `SentinelX-Confirmed-Patterns` fixtures if configured."""

    def __init__(self, fixture_path: Path | None = None) -> None:
        self._fixture_path = fixture_path

    def load_trusted_patterns(self) -> list[MemoryRecord]:
        """Return validated confirmed-pattern records, or `[]` when unconfigured."""
        if self._fixture_path is None or not self._fixture_path.is_file():
            return []
        raw_items = json.loads(self._fixture_path.read_text(encoding="utf-8"))
        if not isinstance(raw_items, list):
            raise ValueError("Trusted confirmed-patterns fixture must be a JSON array.")
        records: list[MemoryRecord] = []
        for item in raw_items:
            rec = MemoryRecord.model_validate(item)
            if str(rec.namespace) != str(MemoryNamespace.CONFIRMED_PATTERNS):
                raise ValueError(
                    "Trusted pattern fixture records must belong to 'SentinelX-Confirmed-Patterns'."
                )
            records.append(rec)
        return records
