"""Service orchestration for Investigation Workspace CRUD and detail assembly."""

from __future__ import annotations

from app.repositories.investigation_audit import (
    DuplicateEntityError,
    EntityNotFoundError,
    InvestigationRepository,
)
from app.schemas.contracts import InvestigationContract
from app.schemas.investigation_audit import EvidenceBundle, InvestigationDetailResponse
from app.services.evidence_service import (
    EvidenceProvider,
    compute_evidence_availability,
    derive_linked_entities,
)


class ResourceNotFoundError(Exception):
    """Raised when a requested resource does not exist."""


class ResourceConflictError(Exception):
    """Raised when creating a resource whose identifier already exists."""


class IdentifierMismatchError(Exception):
    """Raised when a path identifier disagrees with the request payload identifier."""


class InvestigationService:
    """Business orchestration for Investigation records and evidence detail views."""

    def __init__(
        self,
        repository: InvestigationRepository,
        evidence_provider: EvidenceProvider | None = None,
    ) -> None:
        self._repo = repository
        self._evidence_provider = evidence_provider

    def create_investigation(self, payload: InvestigationContract) -> InvestigationContract:
        """Create a new investigation; rejects duplicate investigation_id."""
        try:
            return self._repo.create(payload)
        except DuplicateEntityError as exc:
            raise ResourceConflictError(str(exc)) from exc

    def get_investigation(self, investigation_id: str) -> InvestigationContract:
        """Retrieve one investigation by ID or raise ResourceNotFoundError."""
        item = self._repo.get_by_id(investigation_id)
        if item is None:
            raise ResourceNotFoundError(f"Investigation '{investigation_id}' not found.")
        return item

    def list_investigations(
        self,
        *,
        account_id: str | None = None,
        status: str | None = None,
        risk_band: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[InvestigationContract], int]:
        """List investigations with SQL-level filtering and pagination."""
        return self._repo.list_paginated(
            account_id=account_id,
            status=status,
            risk_band=risk_band,
            limit=limit,
            offset=offset,
        )

    def replace_investigation(
        self,
        investigation_id: str,
        payload: InvestigationContract,
    ) -> InvestigationContract:
        """Replace an existing investigation atomically using full canonical payload."""
        if payload.investigation_id != investigation_id:
            raise IdentifierMismatchError(
                f"Path investigation_id '{investigation_id}' does not match "
                f"payload investigation_id '{payload.investigation_id}'."
            )
        try:
            return self._repo.replace(investigation_id, payload)
        except EntityNotFoundError as exc:
            raise ResourceNotFoundError(str(exc)) from exc

    def get_investigation_detail(
        self,
        investigation_id: str,
    ) -> InvestigationDetailResponse:
        """Assemble Investigation detail with resolved events, signals, and entities."""
        investigation = self.get_investigation(investigation_id)
        ref_ids = list(
            dict.fromkeys(
                entry.ref_id
                for entry in investigation.timeline
                if entry.ref_id is not None
            )
        )

        if self._evidence_provider is None:
            availability = compute_evidence_availability(
                events_available=False,
                signals_available=False,
                resolved_count=0,
                unresolved_count=len(ref_ids),
                requested_count=len(ref_ids),
            )
            return InvestigationDetailResponse(
                investigation=investigation,
                evidence=EvidenceBundle(),
                linked_entities=[],
                unresolved_refs=ref_ids,
                evidence_source="unavailable",
                evidence_availability=availability,
            )

        evt_res = self._evidence_provider.resolve_events(ref_ids)
        resolved_event_ids = {e.event_id for e in evt_res.events}
        remaining_for_signals = [rid for rid in ref_ids if rid not in resolved_event_ids]

        sig_res = self._evidence_provider.resolve_signals(remaining_for_signals)
        resolved_signal_ids = {s.signal_id for s in sig_res.signals}

        unresolved_refs = [
            rid
            for rid in ref_ids
            if rid not in resolved_event_ids and rid not in resolved_signal_ids
        ]

        linked_entities = derive_linked_entities(evt_res.events, sig_res.signals)
        resolved_count = len(resolved_event_ids) + len(resolved_signal_ids)
        availability = compute_evidence_availability(
            events_available=evt_res.available,
            signals_available=sig_res.available,
            resolved_count=resolved_count,
            unresolved_count=len(unresolved_refs),
            requested_count=len(ref_ids),
        )

        return InvestigationDetailResponse(
            investigation=investigation,
            evidence=EvidenceBundle(events=evt_res.events, signals=sig_res.signals),
            linked_entities=linked_entities,
            unresolved_refs=unresolved_refs,
            evidence_source=self._evidence_provider.source_name,
            evidence_availability=availability,
        )
