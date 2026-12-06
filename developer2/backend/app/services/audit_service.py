"""Service orchestration for append-only Decision Audit APIs and detail assembly."""

from __future__ import annotations

from app.repositories.investigation_audit import AuditRepository, DuplicateEntityError
from app.schemas.contracts import AuditContract
from app.schemas.investigation_audit import AuditDetailResponse, EvidenceBundle
from app.services.evidence_service import EvidenceProvider, compute_evidence_availability
from app.services.investigation_service import ResourceConflictError, ResourceNotFoundError


class AuditService:
    """Business orchestration for immutable Decision Audit traces."""

    def __init__(
        self,
        repository: AuditRepository,
        evidence_provider: EvidenceProvider | None = None,
    ) -> None:
        self._repo = repository
        self._evidence_provider = evidence_provider

    def create_audit(self, payload: AuditContract) -> AuditContract:
        """Persist an immutable Decision Audit trace; rejects duplicate trace_id."""
        try:
            return self._repo.create(payload)
        except DuplicateEntityError as exc:
            raise ResourceConflictError(str(exc)) from exc

    def get_audit(self, trace_id: str) -> AuditContract:
        """Retrieve one Decision Audit trace by trace_id or raise ResourceNotFoundError."""
        item = self._repo.get_by_id(trace_id)
        if item is None:
            raise ResourceNotFoundError(f"Audit trace '{trace_id}' not found.")
        return item

    def list_audits(
        self,
        *,
        rule_version: str | None = None,
        recommendation: str | None = None,
        created_from: str | None = None,
        created_to: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[AuditContract], int]:
        """List audit traces with SQL-level filtering and pagination."""
        return self._repo.list_paginated(
            rule_version=rule_version,
            recommendation=recommendation,
            created_from=created_from,
            created_to=created_to,
            limit=limit,
            offset=offset,
        )

    def get_audit_detail(self, trace_id: str) -> AuditDetailResponse:
        """Assemble Decision Audit detail with resolved events and signals."""
        audit = self.get_audit(trace_id)
        event_ids = list(dict.fromkeys(audit.event_ids))
        signal_ids = list(dict.fromkeys(audit.signal_ids))
        requested_count = len(event_ids) + len(signal_ids)

        if self._evidence_provider is None:
            availability = compute_evidence_availability(
                events_available=False,
                signals_available=False,
                resolved_count=0,
                unresolved_count=requested_count,
                requested_count=requested_count,
            )
            return AuditDetailResponse(
                audit=audit,
                evidence=EvidenceBundle(),
                unresolved_event_ids=event_ids,
                unresolved_signal_ids=signal_ids,
                evidence_source="unavailable",
                evidence_availability=availability,
            )

        evt_res = self._evidence_provider.resolve_events(event_ids)
        sig_res = self._evidence_provider.resolve_signals(signal_ids)
        resolved_count = len(evt_res.events) + len(sig_res.signals)
        unresolved_count = len(evt_res.unresolved_ids) + len(sig_res.unresolved_ids)

        availability = compute_evidence_availability(
            events_available=evt_res.available,
            signals_available=sig_res.available,
            resolved_count=resolved_count,
            unresolved_count=unresolved_count,
            requested_count=requested_count,
        )

        return AuditDetailResponse(
            audit=audit,
            evidence=EvidenceBundle(events=evt_res.events, signals=sig_res.signals),
            unresolved_event_ids=evt_res.unresolved_ids,
            unresolved_signal_ids=sig_res.unresolved_ids,
            evidence_source=self._evidence_provider.source_name,
            evidence_availability=availability,
        )
