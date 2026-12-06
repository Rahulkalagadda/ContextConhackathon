"""Tests for Phase 6 agent execution, A/B fairness, memory mapping, and GT isolation."""

from __future__ import annotations

import ast
import json
import shutil
from collections.abc import Sequence
from pathlib import Path

from app.benchmark.agent_executor import BenchmarkAgentExecutor
from app.benchmark.config import ReplayConfig
from app.benchmark.dataset_loader import LoadedDataset, load_dataset
from app.benchmark.experiment_runner import run_paired_experiment
from app.benchmark.memory.models import MemoryRecord
from app.benchmark.replay_engine import run_single_replay
from app.generation.config import DatasetGenerationConfig
from app.generation.dataset_generator import generate_dataset
from app.schemas.contracts import (
    AgentId,
    BenchmarkMode,
    BenchmarkStatus,
    EventContract,
    EventType,
    SignalContract,
)


def _build_two_step_dataset() -> LoadedDataset:
    """Create a synthetic dataset where SupportAgent signal feeds TransactionAgent via memory."""
    sup_evt = EventContract.model_validate(
        {
            "event_id": "evt_step_1_sup",
            "account_id": "acct_ab_test",
            "event_type": "support_ticket",
            "event_timestamp": "2026-12-05T10:00:00Z",
            "channel": "support_portal",
            "device_id": "dev_ab_1",
            "ip_address": "203.0.113.55",
            "attributes": {
                "support_ticket_id": "tkt_ab_1",
                "bypass_mfa_requested": True,
                "urgent_access_request": True,
            },
        }
    )
    tx_evt = EventContract.model_validate(
        {
            "event_id": "evt_step_2_tx",
            "account_id": "acct_ab_test",
            "event_type": "transaction_initiated",
            "event_timestamp": "2026-12-05T10:20:00Z",
            "channel": "web",
            "device_id": "dev_ab_1",
            "ip_address": "203.0.113.55",
            "attributes": {
                "amount": 500.0,
                "currency": "USD",
                "beneficiary_id": "ben_ab_1",
            },
        }
    )
    login_evt = EventContract.model_validate(
        {
            "event_id": "evt_step_3_login",
            "account_id": "acct_ab_test",
            "event_type": "login_attempt",
            "event_timestamp": "2026-12-05T10:30:00Z",
            "channel": "web",
            "device_id": "dev_ab_1",
            "ip_address": "203.0.113.55",
            "attributes": {"success": True},
        }
    )
    return LoadedDataset(
        dataset_id="two_step_ab",
        manifest_id=None,
        events_sha256="a" * 64,
        event_count=3,
        account_count=1,
        events=[sup_evt, tx_evt, login_evt],
    )


def test_ab_fairness_and_shared_memory_reaches_agent_input_context() -> None:
    ds = _build_two_step_dataset()
    cfg = ReplayConfig(dataset_id="two_step_ab")

    exp = run_paired_experiment(
        experiment_id="exp_fair_1",
        run_a_id="run_a",
        run_b_id="run_b",
        dataset=ds,
        config=cfg,
    )

    assert exp.experimental_invariants["dataset_sha256_match"] is True
    assert exp.experimental_invariants["event_count_match"] is True
    assert exp.experimental_invariants["event_order_match"] is True
    assert exp.experimental_invariants["common_context_match"] is True
    assert exp.experimental_invariants["no_memory_retrieval_disabled"] is True
    assert exp.experimental_invariants["isolated_memory_adapters"] is True

    # Partial coverage is explicitly reported (Login/Device adapters not injected)
    assert exp.agent_coverage.partial_coverage is True
    assert exp.agent_coverage.unavailable_agents == ["device_agent", "login_agent"]

    # Login event is recorded as unsupported_agent_missing with zero fabricated signals
    login_trace_a = exp.run_no_memory.traces[2]
    assert login_trace_a.execution_status == "unsupported_agent_missing"
    assert login_trace_a.signals == []

    # Step 2 transaction in no_memory has retrieval disabled and does NOT see SupportAgent signal
    tx_trace_no_mem = exp.run_no_memory.traces[1]
    assert tx_trace_no_mem.retrieval.enabled is False
    assert tx_trace_no_mem.retrieval.status == "disabled"
    assert tx_trace_no_mem.context_provenance.memory_records_mapped_to_agent == 0
    assert tx_trace_no_mem.signals == []

    # Step 2 transaction in shared_memory retrieves SupportAgent signal into TransactionContext
    tx_trace_shared = exp.run_shared_memory.traces[1]
    assert tx_trace_shared.retrieval.enabled is True
    assert tx_trace_shared.retrieval.status == "retrieved_with_records"
    assert tx_trace_shared.retrieval.retrieved_count == 1
    assert tx_trace_shared.context_provenance.memory_records_mapped_to_agent == 1
    assert [s.signal_type for s in tx_trace_shared.signals] == [
        "transaction_after_suspicious_activity"
    ]

    # Repeated runs produce identical replay_output_hash
    exp2 = run_paired_experiment(
        experiment_id="exp_fair_2",
        run_a_id="run_a2",
        run_b_id="run_b2",
        dataset=ds,
        config=cfg,
    )
    assert exp.run_no_memory.replay_output_hash == exp2.run_no_memory.replay_output_hash
    assert exp.run_shared_memory.replay_output_hash == exp2.run_shared_memory.replay_output_hash


def test_optional_injected_login_adapter_and_agent_error_handling() -> None:
    class _StubLoginAdapter:
        @property
        def agent_id(self) -> AgentId:
            return AgentId.LOGIN_AGENT

        def analyze(
            self,
            event: EventContract,
            *,
            prior_events: Sequence[EventContract],
            shared_memory_records: Sequence[MemoryRecord],
        ) -> list[SignalContract]:
            return []

    class _BrokenLoginAdapter:
        @property
        def agent_id(self) -> AgentId:
            return AgentId.LOGIN_AGENT

        def analyze(
            self,
            event: EventContract,
            *,
            prior_events: Sequence[EventContract],
            shared_memory_records: Sequence[MemoryRecord],
        ) -> list[SignalContract]:
            raise RuntimeError("Simulated login adapter crash")

    ds = _build_two_step_dataset()
    exec_ok = BenchmarkAgentExecutor(
        external_adapters={EventType.LOGIN_ATTEMPT: _StubLoginAdapter()}
    )
    assert "login_agent" in exec_ok.coverage_summary().available_agents
    out_ok = run_single_replay(
        run_id="run_stub_ok",
        mode=BenchmarkMode.NO_MEMORY,
        dataset=ds,
        config=ReplayConfig(dataset_id="two_step_ab"),
        executor=exec_ok,
    )
    assert out_ok.benchmark.status == BenchmarkStatus.COMPLETED
    assert out_ok.traces[2].execution_status == "executed"

    exec_err = BenchmarkAgentExecutor(
        external_adapters={EventType.LOGIN_ATTEMPT: _BrokenLoginAdapter()}
    )
    out_err = run_single_replay(
        run_id="run_stub_err",
        mode=BenchmarkMode.NO_MEMORY,
        dataset=ds,
        config=ReplayConfig(dataset_id="two_step_ab"),
        executor=exec_err,
    )
    assert out_err.benchmark.status == BenchmarkStatus.FAILED
    assert out_err.traces[2].execution_status == "agent_error"
    assert out_err.benchmark.metrics["agent_error_count"] == 1


def test_ground_truth_isolation_when_absent_or_corrupted_and_static_ast(tmp_path: Path) -> None:
    fixtures_root = tmp_path / "fixtures"
    ds_dir = fixtures_root / "generated"
    generate_dataset(DatasetGenerationConfig(seed=42, num_accounts=10, num_scenarios=12), ds_dir)

    # Run 1 with normal ground_truth
    loaded_1 = load_dataset(fixtures_root, "generated")
    out_1 = run_paired_experiment(
        experiment_id="exp_gt_1",
        run_a_id="r1a",
        run_b_id="r1b",
        dataset=loaded_1,
        config=ReplayConfig(dataset_id="generated"),
    )

    # Corrupt ground_truth.json and verify identical replay
    gt_file = ds_dir / "ground_truth" / "ground_truth.json"
    gt_file.write_text("{{{CORRUPT_GROUND_TRUTH_SHOULD_NOT_BE_READ", encoding="utf-8")
    loaded_2 = load_dataset(fixtures_root, "generated")
    out_2 = run_paired_experiment(
        experiment_id="exp_gt_2",
        run_a_id="r2a",
        run_b_id="r2b",
        dataset=loaded_2,
        config=ReplayConfig(dataset_id="generated"),
    )
    assert out_1.run_no_memory.replay_output_hash == out_2.run_no_memory.replay_output_hash
    assert out_1.run_shared_memory.replay_output_hash == out_2.run_shared_memory.replay_output_hash

    # Delete ground_truth directory completely and verify replay still succeeds identically
    shutil.rmtree(ds_dir / "ground_truth")
    loaded_3 = load_dataset(fixtures_root, "generated")
    out_3 = run_paired_experiment(
        experiment_id="exp_gt_3",
        run_a_id="r3a",
        run_b_id="r3b",
        dataset=loaded_3,
        config=ReplayConfig(dataset_id="generated"),
    )
    assert out_1.run_shared_memory.replay_output_hash == out_3.run_shared_memory.replay_output_hash

    # Verify memory traces contain zero forbidden ground-truth labels
    forbidden = {
        "is_attack",
        "attack_family",
        "malicious_event_ids",
        "campaign_role",
        "expected_outcome",
    }
    for trace in out_3.run_shared_memory.traces:
        raw_trace = json.dumps(trace.model_dump(mode="json"))
        for term in forbidden:
            assert term not in raw_trace

    # AST check: benchmark runtime modules must never import ground_truth or generation
    app_dir = Path(__file__).resolve().parents[1] / "app"
    benchmark_files = list((app_dir / "benchmark").rglob("*.py")) + [
        app_dir / "services" / "benchmark_service.py",
        app_dir / "api" / "routes" / "benchmarks.py",
    ]
    for file_path in benchmark_files:
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "ground_truth" not in node.module
                assert "generation" not in node.module
