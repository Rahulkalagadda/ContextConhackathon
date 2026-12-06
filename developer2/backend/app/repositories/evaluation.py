"""SQLite repository for persisted Phase 7 EvaluationReport records."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.evaluation.models import EvaluationReportPayload
from app.models.entities import EvaluationReportModel
from app.repositories.investigation_audit import DuplicateEntityError


class EvaluationRepository:
    """Persistence operations for evaluation reports."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _to_payload(self, row: EvaluationReportModel) -> EvaluationReportPayload:
        return EvaluationReportPayload.model_validate(row.report_json)

    def save_report(
        self,
        report: EvaluationReportPayload,
        report_files: dict[str, str],
    ) -> EvaluationReportPayload:
        """Persist an EvaluationReportPayload; raises DuplicateEntityError on PK collision."""
        dumped = report.model_dump(mode="json")
        row = EvaluationReportModel(
            report_id=report.report_id,
            experiment_id=report.experiment_id,
            dataset_id=report.dataset_id,
            evaluation_version=report.evaluation_version,
            generated_at=str(dumped["generated_at"]),
            metrics_json={
                "no_memory": dumped["no_memory_evaluation"],
                "shared_memory": dumped["shared_memory_evaluation"],
            },
            comparison_json=list(dumped["comparison_results"]),
            report_json=dumped,
            report_files_json=dict(report_files),
        )
        self._session.add(row)
        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise DuplicateEntityError(
                f"Evaluation report '{report.report_id}' already exists."
            ) from exc
        self._session.refresh(row)
        return self._to_payload(row)

    def get_by_id(self, report_id: str) -> EvaluationReportPayload | None:
        row = self._session.get(EvaluationReportModel, report_id)
        if row is None:
            return None
        return self._to_payload(row)

    def get_by_experiment_id(
        self,
        experiment_id: str,
        *,
        evaluation_version: str | None = None,
    ) -> EvaluationReportPayload | None:
        stmt = select(EvaluationReportModel).where(
            EvaluationReportModel.experiment_id == experiment_id
        )
        if evaluation_version is not None:
            stmt = stmt.where(EvaluationReportModel.evaluation_version == evaluation_version)
        stmt = stmt.order_by(EvaluationReportModel.generated_at.desc())
        row = self._session.scalars(stmt).first()
        if row is None:
            return None
        return self._to_payload(row)

    def list_paginated(
        self,
        *,
        experiment_id: str | None = None,
        dataset_id: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[EvaluationReportPayload], int]:
        filters = []
        if experiment_id is not None:
            filters.append(EvaluationReportModel.experiment_id == experiment_id)
        if dataset_id is not None:
            filters.append(EvaluationReportModel.dataset_id == dataset_id)

        count_stmt = select(func.count(EvaluationReportModel.report_id))
        data_stmt = select(EvaluationReportModel)
        for cond in filters:
            count_stmt = count_stmt.where(cond)
            data_stmt = data_stmt.where(cond)

        total = int(self._session.scalar(count_stmt) or 0)
        data_stmt = (
            data_stmt.order_by(
                EvaluationReportModel.generated_at.desc(),
                EvaluationReportModel.report_id.asc(),
            )
            .offset(offset)
            .limit(limit)
        )
        rows = self._session.scalars(data_stmt).all()
        return [self._to_payload(row) for row in rows], total
