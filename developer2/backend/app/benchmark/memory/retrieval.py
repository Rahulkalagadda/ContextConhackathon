"""Helpers to build grounded MemoryRecords and execute audited memory retrieval."""

from __future__ import annotations

import hashlib
import time
from typing import Any

from app.benchmark.memory.base import MemoryAdapter
from app.benchmark.memory.models import (
    MemoryQuery,
    MemoryRecord,
    MemoryRetrievalOutcome,
)
from app.schemas.contracts import EventContract, MemoryNamespace, SignalContract

# Grounded operational attributes allowed for exact-match behavioral correlation.
_SEARCHABLE_ATTRIBUTE_KEYS: tuple[str, ...] = (
    "asn",
    "device_fingerprint",
    "recovery_script_signature",
    "beneficiary_cluster",
    "beneficiary_id",
    "user_agent_family",
    "support_ticket_id",
)


def extract_searchable_attributes(event: EventContract) -> dict[str, str]:
    """Extract non-sensitive grounded operational attributes from an EventContract."""
    extracted: dict[str, str] = {}
    for key in _SEARCHABLE_ATTRIBUTE_KEYS:
        val: Any = event.attributes.get(key)
        if isinstance(val, str) and val.strip():
            extracted[key] = val.strip()
    return extracted


def build_raw_signal_memory_record(
    signal: SignalContract,
    source_event: EventContract,
) -> MemoryRecord:
    """Convert an emitted SignalContract into a grounded `SentinelX-Raw-Signals` record."""
    digest = hashlib.sha256(f"raw|{signal.signal_id}".encode()).hexdigest()[:12]
    summary = (
        f"{signal.agent_id} emitted {signal.signal_type} "
        f"({signal.severity}, conf={signal.confidence:.2f})"
    )
    return MemoryRecord(
        memory_id=f"mem_raw_{digest}",
        namespace=MemoryNamespace.RAW_SIGNALS,
        account_id=signal.account_id,
        source_agent_id=signal.agent_id,
        source_event_id=signal.event_id,
        source_signal_id=signal.signal_id,
        signal_type=signal.signal_type,
        severity=signal.severity,
        confidence=signal.confidence,
        observed_at=signal.observed_at,
        recommended_action=signal.recommended_action,
        summary=summary,
        evidence=list(signal.evidence),
        related_entities=list(signal.related_entities),
        searchable_attributes=extract_searchable_attributes(source_event),
    )


def build_memory_query(
    event: EventContract,
    *,
    allowed_namespaces: tuple[MemoryNamespace, ...],
    max_results: int,
) -> MemoryQuery:
    """Build a grounded MemoryQuery from one EventContract."""
    return MemoryQuery(
        account_id=event.account_id,
        event_id=event.event_id,
        observed_at=event.event_timestamp,
        device_id=event.device_id,
        ip_address=event.ip_address,
        searchable_attributes=extract_searchable_attributes(event),
        allowed_namespaces=allowed_namespaces,
        max_results=max_results,
    )


def retrieve_for_event(
    *,
    adapter: MemoryAdapter,
    event: EventContract,
    enabled: bool,
    allowed_namespaces: tuple[MemoryNamespace, ...],
    max_results: int,
) -> MemoryRetrievalOutcome:
    """Execute audited retrieval; returns disabled outcome immediately when `enabled=False`."""
    query = build_memory_query(
        event,
        allowed_namespaces=allowed_namespaces,
        max_results=max_results,
    )
    query_keys = ["account_id"]
    if query.device_id:
        query_keys.append("device_id")
    if query.ip_address:
        query_keys.append("ip_address")
    query_keys.extend(sorted(query.searchable_attributes.keys()))

    if not enabled:
        return MemoryRetrievalOutcome(
            enabled=False,
            status="disabled",
            records=[],
            retrieved_count=0,
            retrieved_memory_ids=[],
            retrieved_namespaces=[],
            query_evidence_keys=query_keys,
            match_reasons={},
            duration_ms=0.0,
            adapter_version=adapter.adapter_version,
        )

    started = time.perf_counter()
    records, match_reasons = adapter.retrieve(query)
    duration_ms = round((time.perf_counter() - started) * 1000.0, 4)

    status = "retrieved_with_records" if records else "retrieved_empty"
    return MemoryRetrievalOutcome(
        enabled=True,
        status=status,
        records=records,
        retrieved_count=len(records),
        retrieved_memory_ids=[r.memory_id for r in records],
        retrieved_namespaces=sorted({str(r.namespace) for r in records}),
        query_evidence_keys=query_keys,
        match_reasons=match_reasons,
        duration_ms=duration_ms,
        adapter_version=adapter.adapter_version,
    )
