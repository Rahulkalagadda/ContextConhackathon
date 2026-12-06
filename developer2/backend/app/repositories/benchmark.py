"""SQLite persistence repository for Benchmark runs, paired experiments, and replay traces."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.benchmark.agent_executor import AgentCoverageSummary
from app.benchmark.results import (
    PairedExperimentOutput,
    ReplayTraceRecord,
    SingleReplayOutput,
)
from app.models.entities import (
    BenchmarkExperimentModel,
    BenchmarkRunModel,
    ReplayTraceModel,
)
from app.repositories.investigation_audit import DuplicateEntityError
from app.schemas.contracts import BenchmarkContract
from app.schemas.schema_validator import validate_contract_roundtrip


class BenchmarkRepository:
    """Persistence operations for benchmark runs, paired experiments, and raw replay traces."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _run_to_contract(self, row: BenchmarkRunModel) -> BenchmarkContract:
        reconstructed = {
            "run_id": row.run_id,
            "mode": row.mode,
            "status": row.status,
            "metrics": dict(row.metrics_json),
            "progress": row.progress,
            "report_url": row.report_url,
        }
        contract = BenchmarkContract.model_validate(reconstructed)
        validate_contract_roundtrip("benchmark", contract)
        return contract

    def _trace_to_model(self, trace: ReplayTraceRecord) -> ReplayTraceModel:
        dumped = trace.model_dump(mode="json")
        return ReplayTraceModel(
            run_id=trace.run_id,
            sequence_index=trace.sequence_index,
            event_id=trace.event_id,
            event_timestamp=str(dumped["event_timestamp"]),
            account_id=trace.account_id,
            agent_id=str(trace.agent_id) if trace.agent_id else None,
            execution_status=trace.execution_status,
            signals_json=list(dumped["signals"]),
            retrieval_json=dict(dumped["retrieval"]),
            context_provenance_json=dict(dumped["context_provenance"]),
            error_message=trace.error_message,
        )

    def _trace_to_schema(self, row: ReplayTraceModel) -> ReplayTraceRecord:
        return ReplayTraceRecord.model_validate(
            {
                "run_id": row.run_id,
                "sequence_index": row.sequence_index,
                "event_id": row.event_id,
                "event_timestamp": row.event_timestamp,
                "account_id": row.account_id,
                "agent_id": row.agent_id,
                "execution_status": row.execution_status,
                "signals": list(row.signals_json),
                "retrieval": dict(row.retrieval_json),
                "context_provenance": dict(row.context_provenance_json),
                "error_message": row.error_message,
            }
        )

    def save_single_run(
        self,
        output: SingleReplayOutput,
        *,
        experiment_id: str | None = None,
        commit: bool = True,
    ) -> BenchmarkContract:
        """Persist a benchmark run and all its replay traces atomically."""
        payload = validate_contract_roundtrip("benchmark", output.benchmark)
        metadata: dict[str, Any] = {
            "dataset_metadata": dict(output.dataset_metadata),
            "agent_coverage": output.agent_coverage.model_dump(mode="json"),
            "execution_summary": dict(output.execution_summary),
            "replay_output_hash": output.replay_output_hash,
            "error_detail": output.error_detail,
        }
        run_model = BenchmarkRunModel(
            run_id=output.benchmark.run_id,
            experiment_id=experiment_id,
            dataset_id=str(output.dataset_metadata["dataset_id"]),
            mode=str(output.benchmark.mode),
            status=str(output.benchmark.status),
            progress=float(output.benchmark.progress),
            report_url=output.benchmark.report_url,
            metrics_json=dict(payload["metrics"]),
            metadata_json=metadata,
            payload_json=payload,
        )
        self._session.add(run_model)
        for trace in output.traces:
            self._session.add(self._trace_to_model(trace))

        if commit:
            try:
                self._session.commit()
            except IntegrityError as exc:
                self._session.rollback()
                raise DuplicateEntityError(
                    f"Benchmark run '{output.benchmark.run_id}' already exists."
                ) from exc
        return self._run_to_contract(run_model)

    def save_paired_experiment(
        self,
        experiment: PairedExperimentOutput,
    ) -> tuple[BenchmarkContract, BenchmarkContract]:
        """Persist both runs, all traces, and experiment metadata in one atomic transaction."""
        try:
            run_a = self.save_single_run(
                experiment.run_no_memory,
                experiment_id=experiment.experiment_id,
                commit=False,
            )
            run_b = self.save_single_run(
                experiment.run_shared_memory,
                experiment_id=experiment.experiment_id,
                commit=False,
            )
            statuses = {str(run_a.status), str(run_b.status)}
            exp_status = "failed" if "failed" in statuses else "completed"
            exp_model = BenchmarkExperimentModel(
                experiment_id=experiment.experiment_id,
                dataset_id=str(experiment.dataset_metadata["dataset_id"]),
                run_a_id=run_a.run_id,
                run_b_id=run_b.run_id,
                status=exp_status,
                metadata_json={
                    "dataset_metadata": dict(experiment.dataset_metadata),
                    "agent_coverage": experiment.agent_coverage.model_dump(mode="json"),
                    "experimental_invariants": dict(experiment.experimental_invariants),
                },
            )
            self._session.add(exp_model)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise DuplicateEntityError(
                f"Benchmark experiment '{experiment.experiment_id}' already exists."
            ) from exc
        return run_a, run_b

    def get_run(self, run_id: str) -> BenchmarkContract | None:
        row = self._session.get(BenchmarkRunModel, run_id)
        if row is None:
            return None
        return self._run_to_contract(row)

    def get_run_with_metadata(
        self,
        run_id: str,
    ) -> tuple[BenchmarkContract, dict[str, Any]] | None:
        row = self._session.get(BenchmarkRunModel, run_id)
        if row is None:
            return None
        return self._run_to_contract(row), dict(row.metadata_json)

    def list_runs_paginated(
        self,
        *,
        mode: str | None = None,
        status: str | None = None,
        dataset_id: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[BenchmarkContract], int]:
        filters = []
        if mode is not None:
            filters.append(BenchmarkRunModel.mode == mode)
        if status is not None:
            filters.append(BenchmarkRunModel.status == status)
        if dataset_id is not None:
            filters.append(BenchmarkRunModel.dataset_id == dataset_id)

        count_stmt = select(func.count(BenchmarkRunModel.run_id))
        data_stmt = select(BenchmarkRunModel)
        for cond in filters:
            count_stmt = count_stmt.where(cond)
            data_stmt = data_stmt.where(cond)

        total = int(self._session.scalar(count_stmt) or 0)
        data_stmt = (
            data_stmt.order_by(
                BenchmarkRunModel.persisted_at.asc(),
                BenchmarkRunModel.run_id.asc(),
            )
            .offset(offset)
            .limit(limit)
        )
        rows = self._session.scalars(data_stmt).all()
        return [self._run_to_contract(row) for row in rows], total

    def list_traces_paginated(
        self,
        run_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ReplayTraceRecord], int]:
        count_stmt = select(func.count(ReplayTraceModel.trace_pk)).where(
            ReplayTraceModel.run_id == run_id
        )
        total = int(self._session.scalar(count_stmt) or 0)

        data_stmt = (
            select(ReplayTraceModel)
            .where(ReplayTraceModel.run_id == run_id)
            .order_by(ReplayTraceModel.sequence_index.asc())
            .offset(offset)
            .limit(limit)
        )
        rows = self._session.scalars(data_stmt).all()
        return [self._trace_to_schema(row) for row in rows], total

    def get_experiment(self, experiment_id: str) -> dict[str, Any] | None:
        exp_row = self._session.get(BenchmarkExperimentModel, experiment_id)
        if exp_row is None:
            return None
        run_a_pair = self.get_run_with_metadata(exp_row.run_a_id)
        run_b_pair = self.get_run_with_metadata(exp_row.run_b_id)
        if run_a_pair is None or run_b_pair is None:
            return None
        run_a, meta_a = run_a_pair
        run_b, meta_b = run_b_pair
        meta = dict(exp_row.metadata_json)
        return {
            "experiment_id": exp_row.experiment_id,
            "dataset_metadata": meta["dataset_metadata"],
            "run_no_memory": run_a,
            "run_shared_memory": run_b,
            "agent_coverage": AgentCoverageSummary.model_validate(meta["agent_coverage"]),
            "execution_summaries": {
                "no_memory": meta_a["execution_summary"],
                "shared_memory": meta_b["execution_summary"],
            },
            "replay_output_hashes": {
                "no_memory": meta_a["replay_output_hash"],
                "shared_memory": meta_b["replay_output_hash"],
            },
            "experimental_invariants": meta["experimental_invariants"],
        }
