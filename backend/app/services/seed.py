"""Development fixture loader and SQLite database seeding service."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.repositories.contracts import RepositoryRegistry
from app.schemas.contracts import (
    AuditContract,
    BenchmarkContract,
    EventContract,
    InvestigationContract,
    SignalContract,
)

logger = get_logger(__name__)


@dataclass(frozen=True)
class SeedSummary:
    events: int
    signals: int
    investigations: int
    audits: int
    benchmarks: int
    skipped_existing: bool = False


def load_validated_fixture[SchemaT: BaseModel](
    fixtures_dir: Path,
    filename: str,
    model_cls: type[SchemaT],
) -> list[SchemaT]:
    """Load a JSON fixture array and validate every item against its Pydantic contract."""
    file_path = fixtures_dir / filename
    if not file_path.exists():
        raise FileNotFoundError(f"Fixture file not found: {file_path}")

    raw_items = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(raw_items, list):
        raise ValueError(f"Expected JSON list in {file_path}, got {type(raw_items).__name__}")

    return [model_cls.model_validate(item) for item in raw_items]


def seed_database(
    session: Session,
    fixtures_dir: Path,
    only_if_empty: bool = False,
) -> SeedSummary:
    """Seed local SQLite tables with validated Phase 1 contract fixtures."""
    registry = RepositoryRegistry(session)

    if only_if_empty:
        existing_counts = (
            registry.events.count(),
            registry.signals.count(),
            registry.investigations.count(),
            registry.audits.count(),
            registry.benchmarks.count(),
        )
        if all(count > 0 for count in existing_counts):
            logger.info(
                "Skipping fixture auto-seed because database tables already contain rows",
                extra={"counts": existing_counts},
            )
            return SeedSummary(
                events=existing_counts[0],
                signals=existing_counts[1],
                investigations=existing_counts[2],
                audits=existing_counts[3],
                benchmarks=existing_counts[4],
                skipped_existing=True,
            )

    events = load_validated_fixture(fixtures_dir, "events.json", EventContract)
    signals = load_validated_fixture(fixtures_dir, "signals.json", SignalContract)
    investigations = load_validated_fixture(
        fixtures_dir, "investigations.json", InvestigationContract
    )
    audits = load_validated_fixture(fixtures_dir, "audits.json", AuditContract)
    benchmarks = load_validated_fixture(fixtures_dir, "benchmarks.json", BenchmarkContract)

    summary = SeedSummary(
        events=registry.events.upsert_many(events),
        signals=registry.signals.upsert_many(signals),
        investigations=registry.investigations.upsert_many(investigations),
        audits=registry.audits.upsert_many(audits),
        benchmarks=registry.benchmarks.upsert_many(benchmarks),
        skipped_existing=False,
    )
    logger.info(
        "Seeded SentinelX local SQLite fixtures",
        extra={
            "events": summary.events,
            "signals": summary.signals,
            "investigations": summary.investigations,
            "audits": summary.audits,
            "benchmarks": summary.benchmarks,
        },
    )
    return summary


def load_memory_fixtures(settings: Settings | None = None) -> dict[str, list[dict[str, Any]]]:
    """Load Phase 1 Memory Explorer placeholder fixtures without requiring Meko."""
    active_settings = settings or get_settings()
    memory_file = active_settings.fixtures_dir / "memory_entries.json"
    if not memory_file.exists():
        return {
            "SentinelX-Raw-Signals": [],
            "SentinelX-Confirmed-Patterns": [],
        }

    payload = json.loads(memory_file.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object in {memory_file}")

    return {
        "SentinelX-Raw-Signals": list(payload.get("SentinelX-Raw-Signals", [])),
        "SentinelX-Confirmed-Patterns": list(payload.get("SentinelX-Confirmed-Patterns", [])),
    }
