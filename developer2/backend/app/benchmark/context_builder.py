"""Deterministic operational-context and shared-memory boundary builder."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.agents.support_agent import SupportContext
from app.agents.transaction_agent import TransactionContext
from app.benchmark.memory.models import MemoryRecord, MemoryRetrievalOutcome
from app.schemas.contracts import EventContract, EventType, SignalContract


class ContextProvenance(BaseModel):
    """Auditability metadata explaining what context an agent received."""

    model_config = ConfigDict(extra="forbid")

    prior_same_account_events: int = Field(ge=0)
    prior_transactions: int = Field(ge=0)
    prior_support_events: int = Field(ge=0)
    prior_mfa_events: int = Field(ge=0)
    common_context_digest: str
    shared_memory_enabled: bool
    memory_records_retrieved: int = Field(ge=0)
    memory_records_mapped_to_agent: int = Field(ge=0)
    cross_account_memory_count: int = Field(ge=0)


def memory_record_to_signal(rec: MemoryRecord) -> SignalContract:
    """Reconstruct a contract-valid SignalContract from a grounded MemoryRecord."""
    return SignalContract(
        signal_id=rec.source_signal_id,
        agent_id=rec.source_agent_id,
        account_id=rec.account_id,
        event_id=rec.source_event_id,
        signal_type=rec.signal_type,
        severity=rec.severity,
        confidence=rec.confidence,
        observed_at=rec.observed_at,
        evidence=list(rec.evidence),
        related_entities=list(rec.related_entities),
        recommended_action=rec.recommended_action,
    )


class ReplayContextTracker:
    """Tracks strictly prior per-account event history identically across A/B modes."""

    def __init__(self) -> None:
        self._by_account: dict[str, list[EventContract]] = defaultdict(list)

    def record_processed_event(self, event: EventContract) -> None:
        """Register an event AFTER it has been evaluated so future events stay isolated."""
        self._by_account[event.account_id].append(event)

    def build_common_parts(self, event: EventContract) -> dict[str, Any]:
        """Derive common same-account operational history strictly prior to `event`."""
        prior = [
            e
            for e in self._by_account.get(event.account_id, ())
            if e.event_id != event.event_id and e.event_timestamp <= event.event_timestamp
        ]
        recent_tx = [
            e for e in prior if str(e.event_type) == str(EventType.TRANSACTION_INITIATED)
        ]
        recent_support = [
            e
            for e in prior
            if str(e.event_type) in {str(EventType.SUPPORT_TICKET), str(EventType.PASSWORD_RESET)}
        ]
        recent_mfa = [
            e for e in prior if str(e.event_type) == str(EventType.MFA_CHALLENGE)
        ]

        # Derive baseline device/IP/channel only from earliest successful login >15m prior.
        known_devices: list[str] = []
        known_ips: list[str] = []
        established_channels: list[str] = []
        for candidate in prior:
            if (
                str(candidate.event_type) == str(EventType.LOGIN_ATTEMPT)
                and candidate.attributes.get("success") is True
                and (event.event_timestamp - candidate.event_timestamp) >= timedelta(minutes=15)
            ):
                if candidate.device_id and candidate.device_id not in known_devices:
                    known_devices.append(candidate.device_id)
                if candidate.ip_address and candidate.ip_address not in known_ips:
                    known_ips.append(candidate.ip_address)
                ch = str(candidate.channel)
                if ch not in established_channels:
                    established_channels.append(ch)
                if "support_portal" not in established_channels:
                    established_channels.append("support_portal")
                break

        return {
            "prior_events": prior,
            "recent_transactions": recent_tx,
            "recent_support_events": recent_support,
            "recent_mfa_events": recent_mfa,
            "known_device_ids": known_devices or None,
            "known_ip_addresses": known_ips or None,
            "established_support_channels": established_channels or None,
        }


def build_agent_contexts(
    *,
    event: EventContract,
    common_parts: dict[str, Any],
    retrieval_outcome: MemoryRetrievalOutcome,
    common_context_digest: str,
) -> tuple[TransactionContext, SupportContext, list[MemoryRecord], ContextProvenance]:
    """Map common context identically in both modes, adding retrieved memory only when enabled."""
    retrieved_records = retrieval_outcome.records if retrieval_outcome.enabled else []

    mapped_prior_signals: list[SignalContract] = []
    cross_account_count = 0
    if retrieval_outcome.enabled:
        for rec in retrieved_records:
            sig = memory_record_to_signal(rec)
            mapped_prior_signals.append(sig)
            if rec.account_id != event.account_id:
                cross_account_count += 1

    # TransactionContext accepts prior_suspicious_signals; same-account signals are evaluated
    # directly by TransactionAgent, while cross-account records remain attached at the boundary.
    tx_context = TransactionContext(
        baseline_avg_amount=None,
        known_beneficiaries=None,
        recent_transactions=tuple(common_parts["recent_transactions"]),
        recent_events=tuple(common_parts["prior_events"]),
        prior_suspicious_signals=tuple(mapped_prior_signals),
    )

    sup_context = SupportContext(
        recent_support_events=tuple(common_parts["recent_support_events"]),
        recent_mfa_events=tuple(common_parts["recent_mfa_events"]),
        established_support_channels=common_parts["established_support_channels"],
        known_device_ids=common_parts["known_device_ids"],
        known_ip_addresses=common_parts["known_ip_addresses"],
    )

    same_account_mapped = sum(
        1 for sig in mapped_prior_signals if sig.account_id == event.account_id
    )
    provenance = ContextProvenance(
        prior_same_account_events=len(common_parts["prior_events"]),
        prior_transactions=len(common_parts["recent_transactions"]),
        prior_support_events=len(common_parts["recent_support_events"]),
        prior_mfa_events=len(common_parts["recent_mfa_events"]),
        common_context_digest=common_context_digest,
        shared_memory_enabled=retrieval_outcome.enabled,
        memory_records_retrieved=len(retrieved_records),
        memory_records_mapped_to_agent=same_account_mapped,
        cross_account_memory_count=cross_account_count,
    )
    return tx_context, sup_context, retrieved_records, provenance
