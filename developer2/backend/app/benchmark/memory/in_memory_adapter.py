"""Deterministic, grounded in-memory experiment adapter."""

from __future__ import annotations

from app.benchmark.config import MEMORY_ADAPTER_VERSION
from app.benchmark.memory.models import MemoryQuery, MemoryRecord
from app.schemas.contracts import MemoryNamespace, RelatedEntityType


class InMemoryExperimentAdapter:
    """Isolated deterministic memory store supporting exact entity & attribute matching."""

    def __init__(self, *, adapter_version: str = MEMORY_ADAPTER_VERSION) -> None:
        self._adapter_version = adapter_version
        self._records: dict[str, MemoryRecord] = {}

    @property
    def adapter_version(self) -> str:
        return self._adapter_version

    def write(self, record: MemoryRecord) -> bool:
        """Persist validated MemoryRecord idempotently by memory_id."""
        validated = MemoryRecord.model_validate(record.model_dump(mode="python"))
        if validated.memory_id in self._records:
            return False
        self._records[validated.memory_id] = validated
        return True

    def retrieve(
        self,
        query: MemoryQuery,
    ) -> tuple[list[MemoryRecord], dict[str, list[str]]]:
        """Retrieve grounded matching records strictly prior to or at `query.observed_at`."""
        allowed = {str(ns) for ns in query.allowed_namespaces}
        scored: list[tuple[int, int, str, str, MemoryRecord, list[str]]] = []

        for rec in self._records.values():
            if str(rec.namespace) not in allowed:
                continue
            # Strictly chronological: never retrieve future memory or same-event output
            if rec.observed_at > query.observed_at or rec.source_event_id == query.event_id:
                continue

            reasons: list[str] = []
            if rec.account_id == query.account_id:
                reasons.append("account_id")

            if query.device_id:
                rec_devices = {
                    ent.entity_id
                    for ent in rec.related_entities
                    if str(ent.entity_type) == str(RelatedEntityType.DEVICE)
                }
                if query.device_id in rec_devices:
                    reasons.append(f"device_id:{query.device_id}")

            if query.ip_address:
                rec_ips = {
                    ent.entity_id
                    for ent in rec.related_entities
                    if str(ent.entity_type) == str(RelatedEntityType.IP_ADDRESS)
                }
                if query.ip_address in rec_ips:
                    reasons.append(f"ip_address:{query.ip_address}")

            for attr_key, attr_val in query.searchable_attributes.items():
                if rec.searchable_attributes.get(attr_key) == attr_val:
                    reasons.append(f"attr:{attr_key}={attr_val}")

            if not reasons:
                continue

            # Deterministic ranking: confirmed patterns first, then more grounded matches
            is_confirmed = 1 if str(rec.namespace) == str(MemoryNamespace.CONFIRMED_PATTERNS) else 0
            ts_str = rec.observed_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            scored.append((is_confirmed, len(reasons), ts_str, rec.memory_id, rec, sorted(reasons)))

        scored.sort(key=lambda item: (-item[0], -item[1], item[2], item[3]))
        top = scored[: query.max_results]
        records = [item[4] for item in top]
        reason_map = {item[4].memory_id: item[5] for item in top}
        return records, reason_map

    def reset(self) -> None:
        self._records.clear()

    def count(self) -> int:
        return len(self._records)

    def list_records(self) -> list[MemoryRecord]:
        return sorted(
            self._records.values(),
            key=lambda r: (r.observed_at, r.memory_id),
        )
