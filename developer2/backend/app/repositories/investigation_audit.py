"""SQLite persistence repositories for Investigation and Decision Audit contracts."""

from __future__ import annotations

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.entities import AuditModel, InvestigationModel
from app.schemas.contracts import AuditContract, InvestigationContract
from app.schemas.schema_validator import validate_contract_roundtrip


class DuplicateEntityError(Exception):
    """Raised when attempting to insert a record with an existing primary key."""


class EntityNotFoundError(Exception):
    """Raised when attempting to replace or access a missing record."""


def _normalize_utc_z_for_sql(value: str) -> str:
    """Normalize an ISO-8601 UTC 'Z' string to fixed 6-digit fractional seconds."""
    if "." in value:
        base, frac_z = value.split(".", 1)
        frac = frac_z.rstrip("Z").ljust(6, "0")[:6]
        return f"{base}.{frac}Z"
    return f"{value[:-1]}.000000Z"


def _sql_normalized_created_at():
    """SQLite expression normalizing `audits.created_at` to fixed microsecond width."""
    col = AuditModel.created_at
    has_dot = func.instr(col, ".") > 0
    with_dot = func.substr(func.replace(col, "Z", "000000"), 1, 26).op("||")("Z")
    without_dot = func.replace(col, "Z", ".000000Z")
    return case((has_dot, with_dot), else_=without_dot)


class InvestigationRepository:
    """Persistence operations for canonical Investigation contracts."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _to_model(self, contract: InvestigationContract) -> InvestigationModel:
        payload = validate_contract_roundtrip("investigation", contract)
        return InvestigationModel(
            investigation_id=contract.investigation_id,
            account_id=contract.account_id,
            risk_score=float(contract.risk_score),
            risk_band=str(contract.risk_band),
            status=str(contract.status),
            recommendation=str(contract.recommendation),
            timeline_json=list(payload["timeline"]),
            payload_json=payload,
        )

    def _to_contract(self, row: InvestigationModel) -> InvestigationContract:
        reconstructed = {
            "investigation_id": row.investigation_id,
            "account_id": row.account_id,
            "risk_score": row.risk_score,
            "risk_band": row.risk_band,
            "status": row.status,
            "timeline": list(row.timeline_json),
            "recommendation": row.recommendation,
        }
        contract = InvestigationContract.model_validate(reconstructed)
        validate_contract_roundtrip("investigation", contract)
        return contract

    def create(self, item: InvestigationContract) -> InvestigationContract:
        """Persist a new Investigation; raises DuplicateEntityError on PK collision."""
        orm_obj = self._to_model(item)
        self._session.add(orm_obj)
        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise DuplicateEntityError(
                f"Investigation '{item.investigation_id}' already exists."
            ) from exc
        self._session.refresh(orm_obj)
        return self._to_contract(orm_obj)

    def upsert(self, item: InvestigationContract) -> InvestigationContract:
        """Insert or update an Investigation contract safely."""
        orm_obj = self._to_model(item)
        merged = self._session.merge(orm_obj)
        self._session.commit()
        self._session.refresh(merged)
        return self._to_contract(merged)

    def replace(
        self,
        investigation_id: str,
        item: InvestigationContract,
    ) -> InvestigationContract:
        """Replace an existing Investigation; raises EntityNotFoundError if missing."""
        existing = self._session.get(InvestigationModel, investigation_id)
        if existing is None:
            raise EntityNotFoundError(f"Investigation '{investigation_id}' not found.")

        payload = validate_contract_roundtrip("investigation", item)
        existing.account_id = item.account_id
        existing.risk_score = float(item.risk_score)
        existing.risk_band = str(item.risk_band)
        existing.status = str(item.status)
        existing.recommendation = str(item.recommendation)
        existing.timeline_json = list(payload["timeline"])
        existing.payload_json = payload

        self._session.commit()
        self._session.refresh(existing)
        return self._to_contract(existing)

    def get_by_id(self, investigation_id: str) -> InvestigationContract | None:
        row = self._session.get(InvestigationModel, investigation_id)
        if row is None:
            return None
        return self._to_contract(row)

    def list_all(
        self,
        *,
        account_id: str | None = None,
        status: str | None = None,
        risk_band: str | None = None,
    ) -> list[InvestigationContract]:
        stmt = select(InvestigationModel)
        if account_id is not None:
            stmt = stmt.where(InvestigationModel.account_id == account_id)
        if status is not None:
            stmt = stmt.where(InvestigationModel.status == status)
        if risk_band is not None:
            stmt = stmt.where(InvestigationModel.risk_band == risk_band)
        stmt = stmt.order_by(InvestigationModel.investigation_id.asc())
        rows = self._session.scalars(stmt).all()
        return [self._to_contract(row) for row in rows]

    def list_paginated(
        self,
        *,
        account_id: str | None = None,
        status: str | None = None,
        risk_band: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[InvestigationContract], int]:
        """Filter in SQL before applying offset/limit and return `(items, filtered_total)`."""
        filters = []
        if account_id is not None:
            filters.append(InvestigationModel.account_id == account_id)
        if status is not None:
            filters.append(InvestigationModel.status == status)
        if risk_band is not None:
            filters.append(InvestigationModel.risk_band == risk_band)

        count_stmt = select(func.count(InvestigationModel.investigation_id))
        data_stmt = select(InvestigationModel)
        for cond in filters:
            count_stmt = count_stmt.where(cond)
            data_stmt = data_stmt.where(cond)

        total = int(self._session.scalar(count_stmt) or 0)
        data_stmt = (
            data_stmt.order_by(InvestigationModel.investigation_id.asc())
            .offset(offset)
            .limit(limit)
        )
        rows = self._session.scalars(data_stmt).all()
        return [self._to_contract(row) for row in rows], total

    def count(self) -> int:
        stmt = select(func.count(InvestigationModel.investigation_id))
        return int(self._session.scalar(stmt) or 0)


class AuditRepository:
    """Persistence operations for canonical Decision Audit contracts."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _to_model(self, contract: AuditContract) -> AuditModel:
        payload = validate_contract_roundtrip("audit", contract)
        return AuditModel(
            trace_id=contract.trace_id,
            rule_version=contract.rule_version,
            recommendation=str(contract.recommendation),
            created_at=str(payload["created_at"]),
            event_ids_json=list(payload["event_ids"]),
            signal_ids_json=list(payload["signal_ids"]),
            memory_refs_json=list(payload["memory_refs"]),
            score_components_json=dict(payload["score_components"]),
            payload_json=payload,
        )

    def _to_contract(self, row: AuditModel) -> AuditContract:
        reconstructed = {
            "trace_id": row.trace_id,
            "event_ids": list(row.event_ids_json),
            "signal_ids": list(row.signal_ids_json),
            "memory_refs": list(row.memory_refs_json),
            "score_components": dict(row.score_components_json),
            "rule_version": row.rule_version,
            "recommendation": row.recommendation,
            "created_at": row.created_at,
        }
        contract = AuditContract.model_validate(reconstructed)
        validate_contract_roundtrip("audit", contract)
        return contract

    def create(self, item: AuditContract) -> AuditContract:
        """Persist a new Audit trace; raises DuplicateEntityError on PK collision."""
        orm_obj = self._to_model(item)
        self._session.add(orm_obj)
        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise DuplicateEntityError(
                f"Audit trace '{item.trace_id}' already exists."
            ) from exc
        self._session.refresh(orm_obj)
        return self._to_contract(orm_obj)

    def upsert(self, item: AuditContract) -> AuditContract:
        """Insert or update an Audit trace contract safely."""
        orm_obj = self._to_model(item)
        merged = self._session.merge(orm_obj)
        self._session.commit()
        self._session.refresh(merged)
        return self._to_contract(merged)

    def get_by_id(self, trace_id: str) -> AuditContract | None:
        row = self._session.get(AuditModel, trace_id)
        if row is None:
            return None
        return self._to_contract(row)

    def list_all(self, *, rule_version: str | None = None) -> list[AuditContract]:
        stmt = select(AuditModel)
        if rule_version is not None:
            stmt = stmt.where(AuditModel.rule_version == rule_version)
        stmt = stmt.order_by(AuditModel.created_at.asc(), AuditModel.trace_id.asc())
        rows = self._session.scalars(stmt).all()
        return [self._to_contract(row) for row in rows]

    def list_paginated(
        self,
        *,
        rule_version: str | None = None,
        recommendation: str | None = None,
        created_from: str | None = None,
        created_to: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[AuditContract], int]:
        """Filter in SQL before applying offset/limit and return `(items, filtered_total)`."""
        filters = []
        if rule_version is not None:
            filters.append(AuditModel.rule_version == rule_version)
        if recommendation is not None:
            filters.append(AuditModel.recommendation == recommendation)
        if created_from is not None:
            filters.append(
                _sql_normalized_created_at() >= _normalize_utc_z_for_sql(created_from)
            )
        if created_to is not None:
            filters.append(
                _sql_normalized_created_at() <= _normalize_utc_z_for_sql(created_to)
            )

        count_stmt = select(func.count(AuditModel.trace_id))
        data_stmt = select(AuditModel)
        for cond in filters:
            count_stmt = count_stmt.where(cond)
            data_stmt = data_stmt.where(cond)

        total = int(self._session.scalar(count_stmt) or 0)
        data_stmt = (
            data_stmt.order_by(_sql_normalized_created_at().asc(), AuditModel.trace_id.asc())
            .offset(offset)
            .limit(limit)
        )
        rows = self._session.scalars(data_stmt).all()
        return [self._to_contract(row) for row in rows], total

    def count(self) -> int:
        stmt = select(func.count(AuditModel.trace_id))
        return int(self._session.scalar(stmt) or 0)
