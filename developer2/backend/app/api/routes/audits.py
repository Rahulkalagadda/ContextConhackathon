"""API routes for append-only Decision Audit traces and detail assembly."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.routes.investigations import get_evidence_provider
from app.core.database import get_db
from app.repositories import AuditRepository
from app.schemas.contracts import AuditContract, RecommendedAction, UTCDatetime
from app.schemas.investigation_audit import AuditDetailResponse, AuditListResponse
from app.services import (
    AuditService,
    EvidenceProvider,
    ResourceConflictError,
    ResourceNotFoundError,
)

router = APIRouter(prefix="/audits", tags=["v1-audits"])


def _format_utc_z(dt: UTCDatetime) -> str:
    if dt.microsecond:
        return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _service(
    db: Session,
    evidence_provider: EvidenceProvider | None = None,
) -> AuditService:
    return AuditService(AuditRepository(db), evidence_provider)


@router.post(
    "",
    response_model=AuditContract,
    status_code=status.HTTP_201_CREATED,
    summary="Create an immutable Decision Audit trace",
)
def create_audit(
    payload: AuditContract,
    db: Session = Depends(get_db),
) -> AuditContract:
    try:
        return _service(db).create_audit(payload)
    except ResourceConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "",
    response_model=AuditListResponse,
    summary="List Decision Audit traces with filtering and bounded pagination",
)
def list_audits(
    rule_version: str | None = Query(default=None, min_length=1),
    recommendation: RecommendedAction | None = Query(default=None),
    created_from: UTCDatetime | None = Query(default=None),
    created_to: UTCDatetime | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> AuditListResponse:
    if created_from is not None and created_to is not None and created_from > created_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="created_from must be less than or equal to created_to.",
        )

    items, total = _service(db).list_audits(
        rule_version=rule_version,
        recommendation=str(recommendation) if recommendation is not None else None,
        created_from=_format_utc_z(created_from) if created_from is not None else None,
        created_to=_format_utc_z(created_to) if created_to is not None else None,
        limit=limit,
        offset=offset,
    )
    return AuditListResponse(items=items, total=total, source="database", api_version="v1")


@router.get(
    "/{trace_id}",
    response_model=AuditContract,
    summary="Retrieve a canonical Decision Audit trace by trace_id",
)
def get_audit(
    trace_id: str,
    db: Session = Depends(get_db),
) -> AuditContract:
    try:
        return _service(db).get_audit(trace_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/{trace_id}/detail",
    response_model=AuditDetailResponse,
    summary="Retrieve a Decision Audit trace alongside resolved event and signal evidence",
)
def get_audit_detail(
    trace_id: str,
    db: Session = Depends(get_db),
    evidence_provider: EvidenceProvider = Depends(get_evidence_provider),
) -> AuditDetailResponse:
    try:
        return _service(db, evidence_provider).get_audit_detail(trace_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
