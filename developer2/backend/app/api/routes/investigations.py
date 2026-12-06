"""API routes for Investigation Workspace CRUD and detail assembly."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.repositories import InvestigationRepository
from app.schemas.contracts import (
    InvestigationContract,
    InvestigationStatus,
    RiskBand,
)
from app.schemas.investigation_audit import (
    InvestigationDetailResponse,
    InvestigationListResponse,
)
from app.services import (
    EvidenceProvider,
    IdentifierMismatchError,
    InvestigationService,
    ResourceConflictError,
    ResourceNotFoundError,
    build_default_evidence_provider,
)

router = APIRouter(prefix="/investigations", tags=["v1-investigations"])


def get_evidence_provider(
    settings: Settings = Depends(get_settings),
) -> EvidenceProvider:
    """FastAPI dependency returning the configured EvidenceProvider."""
    return build_default_evidence_provider(settings)


def _service(
    db: Session,
    evidence_provider: EvidenceProvider | None = None,
) -> InvestigationService:
    return InvestigationService(InvestigationRepository(db), evidence_provider)


@router.post(
    "",
    response_model=InvestigationContract,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new canonical Investigation record",
)
def create_investigation(
    payload: InvestigationContract,
    db: Session = Depends(get_db),
) -> InvestigationContract:
    try:
        return _service(db).create_investigation(payload)
    except ResourceConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "",
    response_model=InvestigationListResponse,
    summary="List investigations with filtering and bounded pagination",
)
def list_investigations(
    account_id: str | None = Query(default=None, min_length=1),
    status_filter: InvestigationStatus | None = Query(default=None, alias="status"),
    risk_band: RiskBand | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> InvestigationListResponse:
    items, total = _service(db).list_investigations(
        account_id=account_id,
        status=str(status_filter) if status_filter is not None else None,
        risk_band=str(risk_band) if risk_band is not None else None,
        limit=limit,
        offset=offset,
    )
    return InvestigationListResponse(items=items, total=total, source="database", api_version="v1")


@router.get(
    "/{investigation_id}",
    response_model=InvestigationContract,
    summary="Retrieve a canonical Investigation by ID",
)
def get_investigation(
    investigation_id: str,
    db: Session = Depends(get_db),
) -> InvestigationContract:
    try:
        return _service(db).get_investigation(investigation_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put(
    "/{investigation_id}",
    response_model=InvestigationContract,
    summary="Replace an existing Investigation with a full canonical payload",
)
def replace_investigation(
    investigation_id: str,
    payload: InvestigationContract,
    db: Session = Depends(get_db),
) -> InvestigationContract:
    try:
        return _service(db).replace_investigation(investigation_id, payload)
    except IdentifierMismatchError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/{investigation_id}/detail",
    response_model=InvestigationDetailResponse,
    summary="Retrieve an Investigation with resolved evidence and linked entities",
)
def get_investigation_detail(
    investigation_id: str,
    db: Session = Depends(get_db),
    evidence_provider: EvidenceProvider = Depends(get_evidence_provider),
) -> InvestigationDetailResponse:
    try:
        return _service(db, evidence_provider).get_investigation_detail(investigation_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
