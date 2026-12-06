"""Service orchestration for Phase 7 evaluation, persistence, and report export."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from app.benchmark.agent_executor import AgentCoverageSummary
from app.benchmark.dataset_loader import DatasetCatalogEntry, list_available_datasets
from app.benchmark.results import ReplayTraceRecord
from app.evaluation.config import (
    CANONICAL_DATASET_ALLOWLIST,
    EVALUATION_VERSION,
    EvaluationConfig,
)
from app.evaluation.evaluation_engine import evaluate_paired_experiment
from app.evaluation.ground_truth_loader import load_evaluation_ground_truth
from app.evaluation.models import EvaluationReportPayload
from app.evaluation.report_generator import (
    render_report_csv,
    render_report_json,
    render_report_markdown,
    write_report_artifacts,
)
from app.repositories import BenchmarkRepository, EvaluationRepository
from app.schemas.contracts import SignalSeverity
from app.services.investigation_service import ResourceNotFoundError


class EvaluationService:
    """Coordinates ground-truth loading, paired A/B evaluation, persistence, and exports."""

    def __init__(
        self,
        *,
        benchmark_repo: BenchmarkRepository,
        evaluation_repo: EvaluationRepository,
        fixtures_dir: Path,
        reports_dir: Path,
        canonical_allowlist: frozenset[str] = CANONICAL_DATASET_ALLOWLIST,
    ) -> None:
        self._bench_repo = benchmark_repo
        self._eval_repo = evaluation_repo
        self._fixtures_dir = fixtures_dir
        self._reports_dir = reports_dir
        self._canonical_allowlist = canonical_allowlist

    def list_canonical_datasets(self) -> list[DatasetCatalogEntry]:
        """Return only intentionally registered evaluation datasets (filters out temp runs)."""
        all_ds = list_available_datasets(self._fixtures_dir)
        return [d for d in all_ds if d.dataset_id in self._canonical_allowlist]

    def _load_all_traces(self, run_id: str) -> list[ReplayTraceRecord]:
        _, total = self._bench_repo.list_traces_paginated(run_id, limit=1, offset=0)
        if total == 0:
            return []
        traces, _ = self._bench_repo.list_traces_paginated(run_id, limit=total, offset=0)
        return traces

    def evaluate_experiment(
        self,
        *,
        experiment_id: str,
        min_alert_severity: SignalSeverity = SignalSeverity.MEDIUM,
        force_regenerate: bool = False,
    ) -> EvaluationReportPayload:
        """Evaluate both runs of an existing paired experiment and persist report artifacts."""
        if not force_regenerate:
            existing = self._eval_repo.get_by_experiment_id(
                experiment_id,
                evaluation_version=EVALUATION_VERSION,
            )
            if existing is not None and (
                existing.evaluation_methodology.get("min_alert_severity")
                == str(min_alert_severity)
            ):
                return existing

        experiment = self._bench_repo.get_experiment(experiment_id)
        if experiment is None:
            raise ResourceNotFoundError(f"Benchmark experiment '{experiment_id}' not found.")

        dataset_meta = experiment["dataset_metadata"]
        dataset_id = str(dataset_meta["dataset_id"])
        dataset_sha256 = str(dataset_meta.get("events_sha256", ""))
        run_a = experiment["run_no_memory"]
        run_b = experiment["run_shared_memory"]
        coverage: AgentCoverageSummary = experiment["agent_coverage"]

        traces_a = self._load_all_traces(run_a.run_id)
        traces_b = self._load_all_traces(run_b.run_id)

        gt = load_evaluation_ground_truth(
            fixtures_dir=self._fixtures_dir,
            dataset_id=dataset_id,
            traces=traces_a,
        )

        if force_regenerate:
            report_id = f"eval_{experiment_id}_{uuid.uuid4().hex[:8]}"
        else:
            digest = hashlib.sha256(
                f"{experiment_id}|{EVALUATION_VERSION}|{min_alert_severity}".encode()
            ).hexdigest()[:8]
            report_id = f"eval_{digest}_{experiment_id}"[:64]

        report = evaluate_paired_experiment(
            report_id=report_id,
            experiment_id=experiment_id,
            dataset_id=dataset_id,
            dataset_sha256=dataset_sha256,
            run_a_id=run_a.run_id,
            traces_a=traces_a,
            run_b_id=run_b.run_id,
            traces_b=traces_b,
            ground_truth=gt,
            agent_coverage=coverage,
            config=EvaluationConfig(min_alert_severity=min_alert_severity),
        )

        report_files = write_report_artifacts(
            report,
            self._reports_dir,
            allow_overwrite=force_regenerate,
        )
        return self._eval_repo.save_report(report, report_files)

    def get_report(self, report_id: str) -> EvaluationReportPayload:
        report = self._eval_repo.get_by_id(report_id)
        if report is None:
            raise ResourceNotFoundError(f"Evaluation report '{report_id}' not found.")
        return report

    def get_experiment_evaluation(self, experiment_id: str) -> EvaluationReportPayload:
        report = self._eval_repo.get_by_experiment_id(experiment_id)
        if report is None:
            raise ResourceNotFoundError(
                f"Evaluation report for experiment '{experiment_id}' not found."
            )
        return report

    def list_reports(
        self,
        *,
        experiment_id: str | None = None,
        dataset_id: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[EvaluationReportPayload], int]:
        return self._eval_repo.list_paginated(
            experiment_id=experiment_id,
            dataset_id=dataset_id,
            limit=limit,
            offset=offset,
        )

    def export_report(
        self,
        report_id: str,
        fmt: str,
    ) -> tuple[str, str, str]:
        """Return `(content, media_type, filename)` for JSON, CSV, or Markdown export."""
        report = self.get_report(report_id)
        if fmt == "json":
            return render_report_json(report), "application/json", f"{report_id}.json"
        if fmt == "csv":
            return render_report_csv(report), "text/csv; charset=utf-8", f"{report_id}.csv"
        if fmt == "markdown":
            return (
                render_report_markdown(report),
                "text/markdown; charset=utf-8",
                f"{report_id}.md",
            )
        raise ValueError(f"Unsupported export format '{fmt}'.")
