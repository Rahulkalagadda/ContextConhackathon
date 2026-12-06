"""API, persistence, report export, dataset allowlist, and isolation tests for Phase 7."""

from __future__ import annotations

import ast
import csv
import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import REPO_ROOT, Settings
from app.evaluation.report_generator import write_report_artifacts
from app.generation.config import DatasetGenerationConfig
from app.generation.dataset_generator import generate_dataset
from app.main import create_app


def _setup_client(tmp_path: Path) -> tuple[TestClient, Path, Path]:
    fixtures_dir = tmp_path / "fixtures"
    reports_dir = fixtures_dir / "reports"
    generate_dataset(
        DatasetGenerationConfig(seed=42, num_accounts=12, num_scenarios=16),
        fixtures_dir / "generated",
    )
    # Temporary dir that must be excluded from canonical evaluation-datasets allowlist
    generate_dataset(
        DatasetGenerationConfig(seed=42, num_accounts=12, num_scenarios=16),
        fixtures_dir / "test-run-1",
    )
    db_path = tmp_path / "eval_dev2.db"
    settings = Settings(
        app_env="testing",
        database_url=f"sqlite:///{db_path.as_posix()}",
        fixtures_dir=fixtures_dir,
        reports_dir=reports_dir,
        log_level="WARNING",
    )
    app = create_app(settings_override=settings)
    return TestClient(app), fixtures_dir, reports_dir


def test_end_to_end_evaluation_persistence_exports_and_allowlist(tmp_path: Path) -> None:
    dev1_db = REPO_ROOT / "backend" / "sentinelx_dev1.db"
    dev1_mtime_before = dev1_db.stat().st_mtime if dev1_db.exists() else None

    client, fixtures_dir, reports_dir = _setup_client(tmp_path)
    with client:
        # 1. Canonical evaluation dataset allowlist filters out test-run-1
        ds_list = client.get("/api/v1/benchmarks/evaluation-datasets")
        assert ds_list.status_code == 200
        assert [d["dataset_id"] for d in ds_list.json()["datasets"]] == ["generated"]

        # 2. Run paired A/B comparison
        cmp_resp = client.post("/api/v1/benchmarks/compare", json={"dataset_id": "generated"})
        assert cmp_resp.status_code == 201
        exp_id = cmp_resp.json()["experiment_id"]

        # 3. Evaluate the experiment
        eval_resp = client.post(
            f"/api/v1/benchmarks/experiments/{exp_id}/evaluate",
            json={"min_alert_severity": "medium"},
        )
        assert eval_resp.status_code == 201
        report = eval_resp.json()
        report_id = report["report_id"]
        assert report["experiment_id"] == exp_id
        assert report["dataset_id"] == "generated"
        assert report["coverage_status"] == "partial_coverage"
        assert report["ground_truth_integrity_status"] == "verified"

        # Verify shared_memory produced higher actionable recall than no_memory on generated data
        nm_recall = report["no_memory_evaluation"]["classification"]["recall"]
        sm_recall = report["shared_memory_evaluation"]["classification"]["recall"]
        assert sm_recall >= nm_recall

        # Verify report files exist under reports_dir
        assert (reports_dir / f"{report_id}.json").is_file()
        assert (reports_dir / f"{report_id}.csv").is_file()
        assert (reports_dir / f"{report_id}.md").is_file()

        # Repeating evaluate without force_regenerate returns same deterministic report
        eval_repeat = client.post(
            f"/api/v1/benchmarks/experiments/{exp_id}/evaluate",
            json={"min_alert_severity": "medium"},
        )
        assert eval_repeat.status_code == 201
        assert eval_repeat.json()["report_id"] == report_id
        assert eval_repeat.json()["comparison_results"] == report["comparison_results"]

        # 4. Retrieve via evaluations APIs & list filters
        assert client.get(f"/api/v1/benchmarks/evaluations/{report_id}").json() == report
        assert (
            client.get(f"/api/v1/benchmarks/experiments/{exp_id}/evaluation").json() == report
        )
        listed = client.get(
            "/api/v1/benchmarks/evaluations",
            params={"experiment_id": exp_id, "dataset_id": "generated"},
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

        # 5. Export JSON, CSV, and Markdown
        exp_json = client.get(f"/api/v1/benchmarks/evaluations/{report_id}/export?format=json")
        assert exp_json.status_code == 200
        assert json.loads(exp_json.text)["report_id"] == report_id

        exp_csv = client.get(f"/api/v1/benchmarks/evaluations/{report_id}/export?format=csv")
        assert exp_csv.status_code == 200
        rows = list(csv.reader(io.StringIO(exp_csv.text)))
        assert rows[0][0] == "metric_name"
        assert len(rows) == len(report["comparison_results"]) + 1

        exp_md = client.get(f"/api/v1/benchmarks/evaluations/{report_id}/export?format=markdown")
        assert exp_md.status_code == 200
        assert "## 1. Executive Summary" in exp_md.text
        assert "## 12. Limitations" in exp_md.text

        # Invalid format -> 422; missing -> 404
        assert (
            client.get(f"/api/v1/benchmarks/evaluations/{report_id}/export?format=xml").status_code
            == 422
        )
        assert client.get("/api/v1/benchmarks/evaluations/eval_missing").status_code == 404
        assert (
            client.post("/api/v1/benchmarks/experiments/exp_missing/evaluate").status_code == 404
        )

        # OpenAPI documents all Phase 7 routes
        paths = client.get("/openapi.json").json()["paths"]
        assert "/api/v1/benchmarks/evaluation-datasets" in paths
        assert "/api/v1/benchmarks/experiments/{experiment_id}/evaluate" in paths
        assert "/api/v1/benchmarks/experiments/{experiment_id}/evaluation" in paths
        assert "/api/v1/benchmarks/evaluations" in paths
        assert "/api/v1/benchmarks/evaluations/{report_id}" in paths
        assert "/api/v1/benchmarks/evaluations/{report_id}/export" in paths

    dev1_mtime_after = dev1_db.stat().st_mtime if dev1_db.exists() else None
    assert dev1_mtime_before == dev1_mtime_after


def test_corrupt_ground_truth_fails_evaluation_cleanly_and_path_traversal_blocked(
    tmp_path: Path,
) -> None:
    client, fixtures_dir, reports_dir = _setup_client(tmp_path)
    with client:
        cmp_resp = client.post("/api/v1/benchmarks/compare", json={"dataset_id": "generated"})
        assert cmp_resp.status_code == 201
        exp_id = cmp_resp.json()["experiment_id"]

        # Corrupt ground truth AFTER replay succeeded
        gt_path = fixtures_dir / "generated" / "ground_truth" / "ground_truth.json"
        gt_path.write_text("{corrupt_gt", encoding="utf-8")

        bad_eval = client.post(f"/api/v1/benchmarks/experiments/{exp_id}/evaluate")
        assert bad_eval.status_code == 422
        assert "Corrupt or invalid ground_truth.json" in bad_eval.json()["detail"]

        # Verify report writer blocks traversal IDs
        from app.evaluation.models import EvaluationReportPayload

        dummy = client.get("/api/v1/benchmarks/evaluations").json()
        assert dummy["total"] == 0
        with pytest.raises(ValueError, match="Invalid report_id"):
            # Build minimal invalid-ID payload check via write_report_artifacts
            write_report_artifacts(
                EvaluationReportPayload.model_construct(report_id="../escape"),
                reports_dir,
            )


def test_agents_and_benchmark_never_import_evaluation_layer() -> None:
    app_dir = Path(__file__).resolve().parents[1] / "app"
    for folder in ("agents", "benchmark"):
        for py_file in (app_dir / folder).rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    assert "evaluation" not in node.module
                    assert "ground_truth" not in node.module
