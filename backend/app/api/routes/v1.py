"""Versioned Phase 1 fixture API endpoints under /api/v1."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.repositories.contracts import RepositoryRegistry
from app.schemas.responses import (
    AuditListResponse,
    BenchmarkListResponse,
    EventListResponse,
    InvestigationListResponse,
    MemoryCategoryFixtureResponse,
    SignalListResponse,
)
from app.services.seed import load_memory_fixtures

router = APIRouter(tags=["v1-fixtures"])

FIXTURE_SOURCE = "sqlite_fixture_store"


@router.get(
    "/events",
    response_model=EventListResponse,
    summary="List fixture events",
)
def list_events(
    account_id: str | None = Query(default=None, description="Optional account_id filter"),
    db: Session = Depends(get_db),
) -> EventListResponse:
    items = RepositoryRegistry(db).events.list_all(account_id=account_id)
    return EventListResponse(items=items, total=len(items), source=FIXTURE_SOURCE)


@router.get(
    "/signals",
    response_model=SignalListResponse,
    summary="List fixture signals",
)
def list_signals(
    account_id: str | None = Query(default=None, description="Optional account_id filter"),
    db: Session = Depends(get_db),
) -> SignalListResponse:
    items = RepositoryRegistry(db).signals.list_all(account_id=account_id)
    return SignalListResponse(items=items, total=len(items), source=FIXTURE_SOURCE)


@router.get(
    "/investigations",
    response_model=InvestigationListResponse,
    summary="List fixture investigations",
)
def list_investigations(
    account_id: str | None = Query(default=None, description="Optional account_id filter"),
    db: Session = Depends(get_db),
) -> InvestigationListResponse:
    items = RepositoryRegistry(db).investigations.list_all(account_id=account_id)
    return InvestigationListResponse(items=items, total=len(items), source=FIXTURE_SOURCE)


@router.get(
    "/audits",
    response_model=AuditListResponse,
    summary="List fixture audits",
)
def list_audits(db: Session = Depends(get_db)) -> AuditListResponse:
    items = RepositoryRegistry(db).audits.list_all()
    return AuditListResponse(items=items, total=len(items), source=FIXTURE_SOURCE)


@router.get(
    "/benchmarks",
    response_model=BenchmarkListResponse,
    summary="List fixture benchmarks",
)
def list_benchmarks(db: Session = Depends(get_db)) -> BenchmarkListResponse:
    items = RepositoryRegistry(db).benchmarks.list_all()
    return BenchmarkListResponse(items=items, total=len(items), source=FIXTURE_SOURCE)


@router.get(
    "/memory",
    response_model=MemoryCategoryFixtureResponse,
    summary="List Phase 1 memory category fixtures",
)
def list_memory_fixtures(
    settings: Settings = Depends(get_settings),
) -> MemoryCategoryFixtureResponse:
    categories = load_memory_fixtures(settings)
    return MemoryCategoryFixtureResponse(
        categories=categories,
        source="local_fixture_file",
        meko_connected=False,
        notice=(
            "Phase 1 fixture data only. Live shared-memory integration with Meko "
            "is deferred to Phase 2."
        ),
    )
