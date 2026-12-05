"""Repository abstraction for SentinelX contract persistence."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import (
    AuditModel,
    BenchmarkModel,
    EventModel,
    InvestigationModel,
    SignalModel,
)
from app.schemas.contracts import (
    AuditContract,
    BenchmarkContract,
    EventContract,
    InvestigationContract,
    SignalContract,
)


class ContractRepository[SchemaT: BaseModel](Protocol):
    """Protocol defining contract persistence operations."""

    def list_all(self, account_id: str | None = None) -> list[SchemaT]: ...

    def get_by_id(self, entity_id: str) -> SchemaT | None: ...

    def upsert_many(self, items: Sequence[SchemaT]) -> int: ...

    def count(self) -> int: ...


@dataclass(frozen=True)
class RepoSpec[ModelT, SchemaT: BaseModel]:
    model_cls: type[ModelT]
    schema_cls: type[SchemaT]
    pk_attr: str
    order_attr: str
    account_filter_attr: str | None
    to_model: Callable[[SchemaT, dict[str, Any]], ModelT]


_RepoSpec = RepoSpec


class SQLiteContractRepository[ModelT, SchemaT: BaseModel]:
    """SQLAlchemy-backed repository parameterized by entity specification."""

    def __init__(self, session: Session, spec: RepoSpec[ModelT, SchemaT]) -> None:
        self._session = session
        self._spec = spec

    def list_all(self, account_id: str | None = None) -> list[SchemaT]:
        stmt = select(self._spec.model_cls)
        if account_id is not None and self._spec.account_filter_attr is not None:
            col = getattr(self._spec.model_cls, self._spec.account_filter_attr)
            stmt = stmt.where(col == account_id)
        order_col = getattr(self._spec.model_cls, self._spec.order_attr)
        stmt = stmt.order_by(order_col.asc())
        rows = self._session.scalars(stmt).all()
        return [self._spec.schema_cls.model_validate(row.payload_json) for row in rows]

    def get_by_id(self, entity_id: str) -> SchemaT | None:
        row = self._session.get(self._spec.model_cls, entity_id)
        if row is None:
            return None
        return self._spec.schema_cls.model_validate(row.payload_json)

    def upsert_many(self, items: Sequence[SchemaT]) -> int:
        count = 0
        for item in items:
            payload = item.model_dump(mode="json")
            orm_obj = self._spec.to_model(item, payload)
            self._session.merge(orm_obj)
            count += 1
        self._session.commit()
        return count

    def count(self) -> int:
        pk_col = getattr(self._spec.model_cls, self._spec.pk_attr)
        stmt = select(func.count(pk_col))
        return int(self._session.scalar(stmt) or 0)


EVENT_REPO_SPEC: _RepoSpec[EventModel, EventContract] = _RepoSpec(
    model_cls=EventModel,
    schema_cls=EventContract,
    pk_attr="event_id",
    order_attr="event_timestamp",
    account_filter_attr="account_id",
    to_model=lambda item, payload: EventModel(
        event_id=item.event_id,
        account_id=item.account_id,
        event_type=str(item.event_type),
        event_timestamp=str(payload["event_timestamp"]),
        channel=str(item.channel),
        payload_json=payload,
    ),
)

SIGNAL_REPO_SPEC: _RepoSpec[SignalModel, SignalContract] = _RepoSpec(
    model_cls=SignalModel,
    schema_cls=SignalContract,
    pk_attr="signal_id",
    order_attr="observed_at",
    account_filter_attr="account_id",
    to_model=lambda item, payload: SignalModel(
        signal_id=item.signal_id,
        agent_id=str(item.agent_id),
        account_id=item.account_id,
        event_id=item.event_id,
        severity=str(item.severity),
        observed_at=str(payload["observed_at"]),
        payload_json=payload,
    ),
)

INVESTIGATION_REPO_SPEC: _RepoSpec[InvestigationModel, InvestigationContract] = _RepoSpec(
    model_cls=InvestigationModel,
    schema_cls=InvestigationContract,
    pk_attr="investigation_id",
    order_attr="investigation_id",
    account_filter_attr="account_id",
    to_model=lambda item, payload: InvestigationModel(
        investigation_id=item.investigation_id,
        account_id=item.account_id,
        risk_score=item.risk_score,
        risk_band=str(item.risk_band),
        status=str(item.status),
        payload_json=payload,
    ),
)

AUDIT_REPO_SPEC: _RepoSpec[AuditModel, AuditContract] = _RepoSpec(
    model_cls=AuditModel,
    schema_cls=AuditContract,
    pk_attr="trace_id",
    order_attr="created_at",
    account_filter_attr=None,
    to_model=lambda item, payload: AuditModel(
        trace_id=item.trace_id,
        rule_version=item.rule_version,
        recommendation=str(item.recommendation),
        created_at=str(payload["created_at"]),
        payload_json=payload,
    ),
)

BENCHMARK_REPO_SPEC: _RepoSpec[BenchmarkModel, BenchmarkContract] = _RepoSpec(
    model_cls=BenchmarkModel,
    schema_cls=BenchmarkContract,
    pk_attr="run_id",
    order_attr="run_id",
    account_filter_attr=None,
    to_model=lambda item, payload: BenchmarkModel(
        run_id=item.run_id,
        mode=str(item.mode),
        status=str(item.status),
        progress=item.progress,
        payload_json=payload,
    ),
)


class RepositoryRegistry:
    """Typed accessors for all contract repositories sharing a DB session."""

    def __init__(self, session: Session) -> None:
        self.events = SQLiteContractRepository(session, EVENT_REPO_SPEC)
        self.signals = SQLiteContractRepository(session, SIGNAL_REPO_SPEC)
        self.investigations = SQLiteContractRepository(session, INVESTIGATION_REPO_SPEC)
        self.audits = SQLiteContractRepository(session, AUDIT_REPO_SPEC)
        self.benchmarks = SQLiteContractRepository(session, BENCHMARK_REPO_SPEC)
