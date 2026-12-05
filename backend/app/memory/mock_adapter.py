"""Local mock collective memory adapter supporting in-memory and SQLite persistence."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.memory.adapter import MemoryAdapter
from app.repositories.intelligence import IntelligenceRepositoryRegistry
from app.schemas.contracts import MemoryNamespace
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    ConfirmedPatternQuery,
    MemoryProviderHealth,
    RawSignalMemoryRecord,
    RawSignalQuery,
)

logger = get_logger(__name__)


def _matches_raw_query(record: RawSignalMemoryRecord, query: RawSignalQuery) -> bool:
    if query.account_id and record.account_id != query.account_id:
        return False
    if query.agent_id and str(record.agent_id) != str(query.agent_id):
        return False
    if query.signal_type and record.signal_type != query.signal_type:
        return False
    if query.severity and str(record.severity) != str(query.severity):
        return False
    if query.device_id:
        if not any(
            str(ent.entity_type) == "device" and ent.entity_id == query.device_id
            for ent in record.related_entities
        ):
            return False
    if query.ip_address:
        if not any(
            str(ent.entity_type) == "ip_address" and ent.entity_id == query.ip_address
            for ent in record.related_entities
        ):
            return False
    if query.query_text:
        needle = query.query_text.strip().lower()
        haystack = " ".join(
            [
                record.memory_id,
                record.signal_id,
                record.account_id,
                record.signal_type,
                *(ev.description for ev in record.evidence),
            ]
        ).lower()
        if needle not in haystack:
            return False
    return True


def _matches_pattern_query(
    record: ConfirmedPatternMemoryRecord, query: ConfirmedPatternQuery
) -> bool:
    if query.account_id and query.account_id not in record.related_identifiers.account_ids:
        return False
    if query.device_id and query.device_id not in record.related_identifiers.device_ids:
        return False
    if query.ip_address and query.ip_address not in record.related_identifiers.ip_addresses:
        return False
    if query.pattern_type and record.pattern_type != query.pattern_type:
        return False
    if query.query_text:
        needle = query.query_text.strip().lower()
        haystack = " ".join(
            [
                record.pattern_id,
                record.pattern_type,
                record.description,
                record.verification_method,
                *record.related_identifiers.account_ids,
                *record.related_identifiers.device_ids,
                *record.related_identifiers.ip_addresses,
            ]
        ).lower()
        if needle not in haystack:
            return False
    return True


class MockMemoryAdapter(MemoryAdapter):
    """Mock collective memory adapter with optional SQLite backing.

    Enforces strict datapack separation between `SentinelX-Raw-Signals`
    (provisional) and `SentinelX-Confirmed-Patterns` (verified only).
    """

    def __init__(
        self,
        session: Session | None = None,
        fallback_active: bool = False,
        requested_provider: str = "mock",
        missing_requirements: list[str] | None = None,
    ) -> None:
        self._session = session
        self._fallback_active = fallback_active
        self._requested_provider = requested_provider
        self._missing_requirements = missing_requirements or []
        self._raw_store: dict[str, RawSignalMemoryRecord] = {}
        self._pattern_store: dict[str, ConfirmedPatternMemoryRecord] = {}

    def _all_raw_records(self) -> list[RawSignalMemoryRecord]:
        if self._session is not None:
            return IntelligenceRepositoryRegistry(self._session).raw_memories.list_all()
        return list(self._raw_store.values())

    def _all_pattern_records(self) -> list[ConfirmedPatternMemoryRecord]:
        if self._session is not None:
            return IntelligenceRepositoryRegistry(
                self._session
            ).confirmed_patterns.list_all()
        return list(self._pattern_store.values())

    def search_raw_signals(
        self, query: RawSignalQuery
    ) -> list[RawSignalMemoryRecord]:
        matches = [
            rec for rec in self._all_raw_records() if _matches_raw_query(rec, query)
        ]
        matches.sort(key=lambda item: (item.observed_at, item.memory_id), reverse=True)
        return matches[: query.limit]

    def write_raw_signal(
        self, record: RawSignalMemoryRecord
    ) -> RawSignalMemoryRecord:
        existing = self._all_raw_records()
        for current in existing:
            if current.memory_id == record.memory_id or current.signal_id == record.signal_id:
                return current

        if self._session is not None:
            IntelligenceRepositoryRegistry(self._session).raw_memories.upsert_many([record])
        else:
            self._raw_store[record.memory_id] = record

        logger.info(
            "Stored provisional raw signal in mock memory",
            extra={
                "datapack": MemoryNamespace.RAW_SIGNALS.value,
                "memory_id": record.memory_id,
                "signal_id": record.signal_id,
            },
        )
        return record

    def search_confirmed_patterns(
        self, query: ConfirmedPatternQuery
    ) -> list[ConfirmedPatternMemoryRecord]:
        matches = [
            rec
            for rec in self._all_pattern_records()
            if _matches_pattern_query(rec, query)
        ]
        matches.sort(key=lambda item: (item.created_at, item.pattern_id), reverse=True)
        return matches[: query.limit]

    def write_confirmed_pattern(
        self, record: ConfirmedPatternMemoryRecord
    ) -> ConfirmedPatternMemoryRecord:
        existing = self._all_pattern_records()
        target_sig_key = tuple(sorted(record.source_signal_ids))
        for current in existing:
            if current.pattern_id == record.pattern_id or (
                current.pattern_type == record.pattern_type
                and tuple(sorted(current.source_signal_ids)) == target_sig_key
            ):
                return current

        if self._session is not None:
            IntelligenceRepositoryRegistry(self._session).confirmed_patterns.upsert_many(
                [record]
            )
        else:
            self._pattern_store[record.pattern_id] = record

        logger.info(
            "Stored verified confirmed pattern in mock memory",
            extra={
                "datapack": MemoryNamespace.CONFIRMED_PATTERNS.value,
                "pattern_id": record.pattern_id,
                "pattern_type": record.pattern_type,
            },
        )
        return record

    def health_check(self) -> MemoryProviderHealth:
        req = "meko" if self._requested_provider == "meko" else "mock"
        return MemoryProviderHealth(
            provider="mock",
            requested_provider=req,
            fallback_active=self._fallback_active,
            configured=True,
            status="fallback_mock" if self._fallback_active else "ready",
            datapacks=[
                MemoryNamespace.RAW_SIGNALS.value,
                MemoryNamespace.CONFIRMED_PATTERNS.value,
            ],
            missing_requirements=self._missing_requirements,
            detail=(
                "Using local mock collective memory adapter because Meko credentials "
                "or SDK are not configured."
                if self._fallback_active
                else "Local mock collective memory adapter active."
            ),
        )
