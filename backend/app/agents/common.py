"""Shared deterministic helpers for Developer 1 domain agents."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

from app.schemas.contracts import (
    AgentId,
    EventContract,
    RecommendedAction,
    RelatedEntity,
    SignalContract,
    SignalEvidence,
    SignalSeverity,
)
from app.schemas.intelligence import RawSignalMemoryRecord


def deterministic_id(prefix: str, *parts: str) -> str:
    """Create a deterministic, collision-resistant identifier from normalized parts."""
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"


def build_event_entities(event: EventContract) -> list[RelatedEntity]:
    """Extract canonical account, device, and IP related entities from an event."""
    entities: list[RelatedEntity] = [
        RelatedEntity(
            entity_type="account",
            entity_id=event.account_id,
            relationship="target_account",
        )
    ]
    if event.device_id:
        entities.append(
            RelatedEntity(
                entity_type="device",
                entity_id=event.device_id,
                relationship="event_device",
            )
        )
    elif isinstance(event.attributes.get("device_fingerprint"), str):
        fp = event.attributes["device_fingerprint"].strip()
        if fp:
            entities.append(
                RelatedEntity(
                    entity_type="device",
                    entity_id=fp,
                    relationship="event_device_fingerprint",
                )
            )
    if event.ip_address:
        entities.append(
            RelatedEntity(
                entity_type="ip_address",
                entity_id=event.ip_address,
                relationship="source_ip",
            )
        )
    return entities


def build_signal(
    *,
    agent_id: AgentId,
    event: EventContract,
    signal_type: str,
    severity: SignalSeverity,
    confidence: float,
    evidence: list[SignalEvidence],
    recommended_action: RecommendedAction,
    extra_entities: Sequence[RelatedEntity] = (),
) -> SignalContract:
    """Construct a contract-valid SignalContract with deterministic ID and clamped confidence."""
    sig_id = deterministic_id(
        "sig",
        str(agent_id),
        event.event_id,
        signal_type,
    )
    entities = build_event_entities(event)
    seen_keys = {(str(item.entity_type), item.entity_id, item.relationship) for item in entities}
    for ent in extra_entities:
        key = (str(ent.entity_type), ent.entity_id, ent.relationship)
        if key not in seen_keys:
            entities.append(ent)
            seen_keys.add(key)

    return SignalContract(
        signal_id=sig_id,
        agent_id=agent_id,
        account_id=event.account_id,
        event_id=event.event_id,
        signal_type=signal_type,
        severity=severity,
        confidence=round(max(0.0, min(1.0, confidence)), 4),
        observed_at=event.event_timestamp,
        evidence=evidence,
        related_entities=entities,
        recommended_action=recommended_action,
    )


def signal_to_raw_memory_record(
    signal: SignalContract,
    source_event_ids: Sequence[str] | None = None,
) -> RawSignalMemoryRecord:
    """Convert a domain signal into a provisional `SentinelX-Raw-Signals` record."""
    event_ids = list(dict.fromkeys(source_event_ids or [signal.event_id]))
    return RawSignalMemoryRecord(
        memory_id=deterministic_id("mem_raw", signal.signal_id),
        signal_id=signal.signal_id,
        account_id=signal.account_id,
        agent_id=signal.agent_id,
        signal_type=signal.signal_type,
        severity=signal.severity,
        confidence=signal.confidence,
        evidence=signal.evidence,
        related_entities=signal.related_entities,
        observed_at=signal.observed_at,
        source_event_ids=event_ids,
        status="provisional",
    )


def dedupe_signals_for_event(
    candidate_signals: Sequence[SignalContract],
    existing_signals: Sequence[SignalContract] = (),
) -> list[SignalContract]:
    """Prevent duplicate `(event_id, signal_type)` emissions within and across runs."""
    seen = {(sig.event_id, sig.signal_type) for sig in existing_signals}
    unique: list[SignalContract] = []
    for sig in candidate_signals:
        key = (sig.event_id, sig.signal_type)
        if key not in seen:
            seen.add(key)
            unique.append(sig)
    return unique
