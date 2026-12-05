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
from app.repositories.intelligence import IntelligenceRepositoryRegistry
from app.schemas.contracts import (
    AgentId,
    AuditContract,
    BenchmarkContract,
    EventContract,
    InvestigationContract,
    SignalContract,
)
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    RawSignalMemoryRecord,
)
from app.services.correlation import CorrelationEngine
from app.services.risk_scoring import RiskScoringEngine
from app.services.verification import VerificationService

logger = get_logger(__name__)


@dataclass(frozen=True)
class SeedSummary:
    events: int
    signals: int
    investigations: int
    audits: int
    benchmarks: int
    raw_signal_memories: int = 0
    confirmed_pattern_memories: int = 0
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


def _seed_missing_items[SchemaT: BaseModel](
    repo: Any,
    items: list[SchemaT],
    id_attr: str,
) -> int:
    """Insert fixture items only if their primary key does not exist yet (preserves user edits)."""
    missing = [
        item for item in items if repo.get_by_id(getattr(item, id_attr)) is None
    ]
    if not missing:
        return len(items)
    repo.upsert_many(missing)
    return len(items)


def seed_database(
    session: Session,
    fixtures_dir: Path,
    only_if_empty: bool = False,
) -> SeedSummary:
    """Seed local SQLite tables with validated Phase 1 and Phase 2 fixtures."""
    registry = RepositoryRegistry(session)
    intel_registry = IntelligenceRepositoryRegistry(session)

    if only_if_empty:
        existing_counts = (
            registry.events.count(),
            registry.signals.count(),
            registry.investigations.count(),
            registry.audits.count(),
            registry.benchmarks.count(),
            intel_registry.raw_memories.count(),
            intel_registry.confirmed_patterns.count(),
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
                raw_signal_memories=existing_counts[5],
                confirmed_pattern_memories=existing_counts[6],
                skipped_existing=True,
            )

    events = load_validated_fixture(fixtures_dir, "events.json", EventContract)
    signals = load_validated_fixture(fixtures_dir, "signals.json", SignalContract)
    investigations = load_validated_fixture(
        fixtures_dir, "investigations.json", InvestigationContract
    )
    audits = load_validated_fixture(fixtures_dir, "audits.json", AuditContract)
    benchmarks = load_validated_fixture(fixtures_dir, "benchmarks.json", BenchmarkContract)

    raw_memories: list[RawSignalMemoryRecord] = []
    if (fixtures_dir / "raw_signal_memories.json").exists():
        raw_memories = load_validated_fixture(
            fixtures_dir, "raw_signal_memories.json", RawSignalMemoryRecord
        )

    confirmed_patterns: list[ConfirmedPatternMemoryRecord] = []
    if (fixtures_dir / "confirmed_pattern_memories.json").exists():
        confirmed_patterns = load_validated_fixture(
            fixtures_dir, "confirmed_pattern_memories.json", ConfirmedPatternMemoryRecord
        )

    summary = SeedSummary(
        events=_seed_missing_items(registry.events, events, "event_id"),
        signals=_seed_missing_items(registry.signals, signals, "signal_id"),
        investigations=_seed_missing_items(
            registry.investigations, investigations, "investigation_id"
        ),
        audits=_seed_missing_items(registry.audits, audits, "trace_id"),
        benchmarks=_seed_missing_items(registry.benchmarks, benchmarks, "run_id"),
        raw_signal_memories=_seed_missing_items(
            intel_registry.raw_memories, raw_memories, "memory_id"
        ),
        confirmed_pattern_memories=_seed_missing_items(
            intel_registry.confirmed_patterns, confirmed_patterns, "pattern_id"
        ),
        skipped_existing=False,
    )

    # Seed baseline Phase 2 intelligence state only when empty (never overwriting user state)
    if intel_registry.correlations.count() == 0 and signals:
        dev1_signals = [
            sig
            for sig in signals
            if str(sig.agent_id) in {str(AgentId.LOGIN_AGENT), str(AgentId.DEVICE_AGENT)}
        ]
        corr_result = CorrelationEngine().correlate(
            dev1_signals,
            confirmed_patterns=confirmed_patterns,
            raw_signals=raw_memories,
        )
        if corr_result.candidates:
            intel_registry.correlations.upsert_many(corr_result.candidates)
            if intel_registry.verifications.count() == 0:
                decisions = [
                    VerificationService().verify(
                        candidate=cand,
                        signals=dev1_signals,
                        historical_evidence=raw_memories,
                        existing_patterns=confirmed_patterns,
                    )
                    for cand in corr_result.candidates
                ]
                intel_registry.verifications.upsert_many(decisions)
            if intel_registry.risk_assessments.count() == 0:
                assessments = [
                    RiskScoringEngine().score(
                        signals=[
                            sig
                            for sig in dev1_signals
                            if sig.signal_id in set(cand.source_signal_ids)
                        ],
                        confirmed_patterns=confirmed_patterns,
                        correlation=cand,
                    )
                    for cand in corr_result.candidates
                ]
                intel_registry.risk_assessments.upsert_many(assessments)

    for agent_enum in (AgentId.LOGIN_AGENT, AgentId.DEVICE_AGENT):
        if intel_registry.get_agent_execution(str(agent_enum)) is None:
            agent_sigs = [sig for sig in signals if str(sig.agent_id) == str(agent_enum)]
            if agent_sigs:
                intel_registry.record_agent_execution(
                    agent_id=str(agent_enum),
                    events_analyzed=len(agent_sigs),
                    generated_signals=agent_sigs,
                    executed_at=agent_sigs[-1].observed_at,
                )

    logger.info(
        "Seeded SentinelX local SQLite fixtures",
        extra={
            "events": summary.events,
            "signals": summary.signals,
            "investigations": summary.investigations,
            "audits": summary.audits,
            "benchmarks": summary.benchmarks,
            "raw_signal_memories": summary.raw_signal_memories,
            "confirmed_pattern_memories": summary.confirmed_pattern_memories,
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
