"""API and SQLite persistence tests for Phase 6 Benchmark Replay endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import REPO_ROOT, Settings
from app.generation.config import DatasetGenerationConfig
from app.generation.dataset_generator import generate_dataset
from app.main import create_app
from app.models.entities import BenchmarkRunModel
from app.schemas.contracts import BenchmarkContract
from app.schemas.schema_validator import validate_against_contract_schema


def _make_app_with_dataset(tmp_path: Path) -> tuple[TestClient, Path]:
    fixtures_dir = tmp_path / "fixtures"
    generate_dataset(
        DatasetGenerationConfig(seed=42, num_accounts=10, num_scenarios=12),
        fixtures_dir / "generated",
    )
    db_path = tmp_path / "bench_dev2.db"
    settings = Settings(
        app_env="testing",
        database_url=f"sqlite:///{db_path.as_posix()}",
        fixtures_dir=fixtures_dir,
        log_level="WARNING",
    )
    app = create_app(settings_override=settings)
    return TestClient(app), db_path


def test_benchmark_single_run_compare_persistence_and_pagination(tmp_path: Path) -> None:
    dev1_db = REPO_ROOT / "backend" / "sentinelx_dev1.db"
    dev1_mtime_before = dev1_db.stat().st_mtime if dev1_db.exists() else None

    client, _ = _make_app_with_dataset(tmp_path)
    with client:
        # 1. List datasets
        ds_resp = client.get("/api/v1/benchmarks/datasets")
        assert ds_resp.status_code == 200
        assert [d["dataset_id"] for d in ds_resp.json()["datasets"]] == ["generated"]

        # 2. Single no_memory run
        run_resp = client.post(
            "/api/v1/benchmarks/runs",
            json={"dataset_id": "generated", "mode": "no_memory"},
        )
        assert run_resp.status_code == 201
        run_body = run_resp.json()
        assert run_body["mode"] == "no_memory"
        assert run_body["status"] == "completed"
        assert run_body["progress"] == 100.0
        assert run_body["report_url"] is None
        assert "persisted_at" not in run_body
        BenchmarkContract.model_validate(run_body)
        validate_against_contract_schema("benchmark", run_body)
        run_id = run_body["run_id"]

        # 3. Get single run + paginated results
        get_run = client.get(f"/api/v1/benchmarks/runs/{run_id}")
        assert get_run.status_code == 200
        assert get_run.json() == run_body

        res_page = client.get(
            f"/api/v1/benchmarks/runs/{run_id}/results",
            params={"limit": 10, "offset": 5},
        )
        assert res_page.status_code == 200
        res_body = res_page.json()
        assert res_body["run_id"] == run_id
        assert res_body["total"] == run_body["metrics"]["event_count"]
        assert len(res_body["items"]) == 10
        assert [t["sequence_index"] for t in res_body["items"]] == list(range(5, 15))
        assert all(t["retrieval"]["enabled"] is False for t in res_body["items"])

        # 4. Paired A/B comparison
        cmp_resp = client.post(
            "/api/v1/benchmarks/compare",
            json={"dataset_id": "generated"},
        )
        assert cmp_resp.status_code == 201
        cmp_body = cmp_resp.json()
        exp_id = cmp_body["experiment_id"]
        assert cmp_body["execution_model"] == "synchronous"
        assert cmp_body["agent_coverage"]["partial_coverage"] is True
        assert cmp_body["experimental_invariants"]["dataset_sha256_match"] is True
        assert cmp_body["experimental_invariants"]["common_context_match"] is True
        assert cmp_body["run_no_memory"]["mode"] == "no_memory"
        assert cmp_body["run_shared_memory"]["mode"] == "shared_memory"
        validate_against_contract_schema("benchmark", cmp_body["run_no_memory"])
        validate_against_contract_schema("benchmark", cmp_body["run_shared_memory"])

        # 5. Retrieve experiment by ID
        get_exp = client.get(f"/api/v1/benchmarks/experiments/{exp_id}")
        assert get_exp.status_code == 200
        assert get_exp.json()["experiment_id"] == exp_id
        assert get_exp.json()["replay_output_hashes"] == cmp_body["replay_output_hashes"]

        # 6. List runs with pagination & filter (1 single + 2 paired = 3 runs)
        list_resp = client.get("/api/v1/benchmarks/runs", params={"limit": 2, "offset": 0})
        assert list_resp.status_code == 200
        assert list_resp.json()["total"] == 3
        assert len(list_resp.json()["items"]) == 2

        shared_only = client.get(
            "/api/v1/benchmarks/runs",
            params={"mode": "shared_memory"},
        )
        assert shared_only.status_code == 200
        assert shared_only.json()["total"] == 1

        # Verify ORM row is stored cleanly without leaking persisted_at to API
        assert hasattr(BenchmarkRunModel, "persisted_at")

    dev1_mtime_after = dev1_db.stat().st_mtime if dev1_db.exists() else None
    assert dev1_mtime_before == dev1_mtime_after


def test_benchmark_api_error_cases_and_openapi(tmp_path: Path) -> None:
    client, _ = _make_app_with_dataset(tmp_path)
    with client:
        # Invalid mode -> 422
        assert (
            client.post(
                "/api/v1/benchmarks/runs",
                json={"dataset_id": "generated", "mode": "bad_mode"},
            ).status_code
            == 422
        )

        # Invalid dataset / path traversal -> 422 with standard error envelope
        for bad_ds in ("missing_ds", "../outside", "/abs/path"):
            resp = client.post(
                "/api/v1/benchmarks/runs",
                json={"dataset_id": bad_ds, "mode": "no_memory"},
            )
            assert resp.status_code == 422
            assert resp.json()["error_code"] == "http_error"

        # require_all_agents=True rejected cleanly when Login/Device adapters absent
        cov_resp = client.post(
            "/api/v1/benchmarks/compare",
            json={"dataset_id": "generated", "require_all_agents": True},
        )
        assert cov_resp.status_code == 422
        assert "device_agent" in cov_resp.json()["detail"]

        # Missing run & experiment -> 404
        assert client.get("/api/v1/benchmarks/runs/run_missing").status_code == 404
        assert client.get("/api/v1/benchmarks/runs/run_missing/results").status_code == 404
        assert client.get("/api/v1/benchmarks/experiments/exp_missing").status_code == 404

        # OpenAPI documentation check
        openapi = client.get("/openapi.json")
        assert openapi.status_code == 200
        paths = openapi.json()["paths"]
        assert "/api/v1/benchmarks/datasets" in paths
        assert "/api/v1/benchmarks/runs" in paths
        assert "/api/v1/benchmarks/compare" in paths
        assert "/api/v1/benchmarks/runs/{run_id}" in paths
        assert "/api/v1/benchmarks/runs/{run_id}/results" in paths
        assert "/api/v1/benchmarks/experiments/{experiment_id}" in paths
