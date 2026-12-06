"""Typed evidence-provider interface and local fixture adapter.

CRITICAL ISOLATION RULE:
Evidence providers must NEVER read, import, or expose evaluation ground-truth
files (`ground_truth/ground_truth.json`).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import Settings
from app.core.logging import get_logger
from app.schemas.contracts import (
    EventContract,
    RelatedEntityType,
    SignalContract,
)
from app.schemas.investigation_audit import (
    EvidenceAvailability,
    LinkedEntityWithProvenance,
)

logger = get_logger("app.services.evidence_service")


@dataclass(frozen=True)
class EventResolutionResult:
    """Result of looking up event IDs through an EvidenceProvider."""

    events: list[EventContract]
    unresolved_ids: list[str]
    available: bool
    source: str


@dataclass(frozen=True)
class SignalResolutionResult:
    """Result of looking up signal IDs through an EvidenceProvider."""

    signals: list[SignalContract]
    unresolved_ids: list[str]
    available: bool
    source: str


class EvidenceProvider(Protocol):
    """Injectable interface resolving EventContract and SignalContract records by ID."""

    @property
    def source_name(self) -> str: ...

    def resolve_events(self, event_ids: Sequence[str]) -> EventResolutionResult: ...

    def resolve_signals(self, signal_ids: Sequence[str]) -> SignalResolutionResult: ...


class InMemoryEvidenceProvider:
    """Deterministic in-memory EvidenceProvider for unit/API testing and DI."""

    def __init__(
        self,
        *,
        events: Sequence[EventContract] = (),
        signals: Sequence[SignalContract] = (),
        events_available: bool = True,
        signals_available: bool = True,
        source: str = "injected_fixture",
    ) -> None:
        self._events = {e.event_id: e for e in events}
        self._signals = {s.signal_id: s for s in signals}
        self._events_available = events_available
        self._signals_available = signals_available
        self._source = source

    @property
    def source_name(self) -> str:
        return self._source

    def resolve_events(self, event_ids: Sequence[str]) -> EventResolutionResult:
        unique_ids = list(dict.fromkeys(event_ids))
        if not self._events_available:
            return EventResolutionResult(
                events=[],
                unresolved_ids=unique_ids,
                available=False,
                source=self._source,
            )
        resolved: list[EventContract] = []
        unresolved: list[str] = []
        for eid in unique_ids:
            if eid in self._events:
                resolved.append(self._events[eid])
            else:
                unresolved.append(eid)
        return EventResolutionResult(
            events=resolved,
            unresolved_ids=unresolved,
            available=True,
            source=self._source,
        )

    def resolve_signals(self, signal_ids: Sequence[str]) -> SignalResolutionResult:
        unique_ids = list(dict.fromkeys(signal_ids))
        if not self._signals_available:
            return SignalResolutionResult(
                signals=[],
                unresolved_ids=unique_ids,
                available=False,
                source=self._source,
            )
        resolved: list[SignalContract] = []
        unresolved: list[str] = []
        for sid in unique_ids:
            if sid in self._signals:
                resolved.append(self._signals[sid])
            else:
                unresolved.append(sid)
        return SignalResolutionResult(
            signals=resolved,
            unresolved_ids=unresolved,
            available=True,
            source=self._source,
        )


class LocalFixtureEvidenceProvider:
    """Reads contract-valid local event/signal fixture files without touching ground truth."""

    def __init__(
        self,
        *,
        events_path: Path | None,
        signals_path: Path | None = None,
        source: str = "local_fixture",
    ) -> None:
        self._events_path = events_path
        self._signals_path = signals_path
        self._source = source

    @property
    def source_name(self) -> str:
        return self._source

    def _load_events_map(self) -> tuple[bool, dict[str, EventContract]]:
        if self._events_path is None or not self._events_path.is_file():
            return False, {}
        events_by_id: dict[str, EventContract] = {}
        for line in self._events_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            evt = EventContract.model_validate(json.loads(line))
            events_by_id[evt.event_id] = evt
        return True, events_by_id

    def _load_signals_map(self) -> tuple[bool, dict[str, SignalContract]]:
        if self._signals_path is None or not self._signals_path.is_file():
            return False, {}
        raw_text = self._signals_path.read_text(encoding="utf-8").strip()
        if not raw_text:
            return True, {}
        signals_by_id: dict[str, SignalContract] = {}
        if raw_text.startswith("["):
            for item in json.loads(raw_text):
                sig = SignalContract.model_validate(item)
                signals_by_id[sig.signal_id] = sig
        else:
            for line in raw_text.splitlines():
                if not line.strip():
                    continue
                sig = SignalContract.model_validate(json.loads(line))
                signals_by_id[sig.signal_id] = sig
        return True, signals_by_id

    def resolve_events(self, event_ids: Sequence[str]) -> EventResolutionResult:
        unique_ids = list(dict.fromkeys(event_ids))
        available, events_by_id = self._load_events_map()
        if not available:
            return EventResolutionResult(
                events=[],
                unresolved_ids=unique_ids,
                available=False,
                source=self._source,
            )
        resolved = [events_by_id[eid] for eid in unique_ids if eid in events_by_id]
        unresolved = [eid for eid in unique_ids if eid not in events_by_id]
        return EventResolutionResult(
            events=resolved,
            unresolved_ids=unresolved,
            available=True,
            source=self._source,
        )

    def resolve_signals(self, signal_ids: Sequence[str]) -> SignalResolutionResult:
        unique_ids = list(dict.fromkeys(signal_ids))
        available, signals_by_id = self._load_signals_map()
        if not available:
            return SignalResolutionResult(
                signals=[],
                unresolved_ids=unique_ids,
                available=False,
                source=self._source,
            )
        resolved = [signals_by_id[sid] for sid in unique_ids if sid in signals_by_id]
        unresolved = [sid for sid in unique_ids if sid not in signals_by_id]
        return SignalResolutionResult(
            signals=resolved,
            unresolved_ids=unresolved,
            available=True,
            source=self._source,
        )


def build_default_evidence_provider(settings: Settings) -> EvidenceProvider:
    """FastAPI dependency factory constructing the configured local evidence provider."""
    return LocalFixtureEvidenceProvider(
        events_path=settings.events_fixture_path,
        signals_path=settings.signals_fixture_path,
        source="local_fixture",
    )


def derive_linked_entities(
    events: Sequence[EventContract],
    signals: Sequence[SignalContract],
) -> list[LinkedEntityWithProvenance]:
    """Derive deduplicated linked entities strictly from resolved Event and Signal objects."""
    buckets: dict[tuple[str, str, str], set[str]] = {}

    def _add(entity_type: RelatedEntityType | str, entity_id: str, rel: str, ref_id: str) -> None:
        key = (str(entity_type), entity_id, rel)
        buckets.setdefault(key, set()).add(ref_id)

    for evt in events:
        _add(RelatedEntityType.ACCOUNT, evt.account_id, "target_account", evt.event_id)
        if evt.device_id:
            _add(RelatedEntityType.DEVICE, evt.device_id, "event_device", evt.event_id)
        if evt.ip_address:
            _add(RelatedEntityType.IP_ADDRESS, evt.ip_address, "source_ip", evt.event_id)

    for sig in signals:
        for ent in sig.related_entities:
            _add(ent.entity_type, ent.entity_id, ent.relationship, sig.signal_id)

    derived: list[LinkedEntityWithProvenance] = []
    for (ent_type, ent_id, rel), refs in sorted(buckets.items()):
        derived.append(
            LinkedEntityWithProvenance(
                entity_type=RelatedEntityType(ent_type),
                entity_id=ent_id,
                relationship=rel,
                provenance_ref_ids=sorted(refs),
            )
        )
    return derived


def compute_evidence_availability(
    *,
    events_available: bool,
    signals_available: bool,
    resolved_count: int,
    unresolved_count: int,
    requested_count: int,
) -> EvidenceAvailability:
    """Summarize provider availability and reference resolution without misreporting."""
    if not events_available and not signals_available:
        return EvidenceAvailability(
            events_available=False,
            signals_available=False,
            resolution_status="source_unavailable",
            detail="Neither event nor signal evidence sources are available.",
        )

    if requested_count == 0:
        return EvidenceAvailability(
            events_available=events_available,
            signals_available=signals_available,
            resolution_status="resolved",
            detail="No evidence references requested.",
        )

    if unresolved_count == 0 and resolved_count == requested_count:
        return EvidenceAvailability(
            events_available=events_available,
            signals_available=signals_available,
            resolution_status="resolved",
            detail=f"Resolved all {resolved_count} requested evidence reference(s).",
        )

    if resolved_count > 0:
        return EvidenceAvailability(
            events_available=events_available,
            signals_available=signals_available,
            resolution_status="partial",
            detail=(
                f"Resolved {resolved_count} of {requested_count} reference(s); "
                f"{unresolved_count} unresolved."
            ),
        )

    return EvidenceAvailability(
        events_available=events_available,
        signals_available=signals_available,
        resolution_status="not_found",
        detail=f"None of the {requested_count} requested reference(s) were found.",
    )
