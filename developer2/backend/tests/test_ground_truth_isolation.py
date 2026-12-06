"""Strict ground-truth isolation and zero-leakage verification tests."""

from __future__ import annotations

import ast
import json
import shutil
from pathlib import Path

import pytest

from app.agents import support_agent, transaction_agent
from app.generation.config import DatasetGenerationConfig
from app.generation.dataset_generator import generate_dataset
from app.generation.ground_truth import (
    FORBIDDEN_EVENT_GROUND_TRUTH_KEYS,
    load_ground_truth,
)
from app.generation.validation import find_forbidden_keys_in_event
from app.schemas.contracts import EventContract


def test_events_jsonl_and_manifest_contain_zero_ground_truth_keys(tmp_path: Path) -> None:
    out = tmp_path / "leakage_check"
    generate_dataset(DatasetGenerationConfig(seed=42, num_accounts=14, num_scenarios=20), out)

    for raw_line in (out / "events.jsonl").read_text(encoding="utf-8").splitlines():
        event_obj = json.loads(raw_line)
        assert find_forbidden_keys_in_event(event_obj) == []
        # Also verify no nested ground-truth key inside attributes
        for key in FORBIDDEN_EVENT_GROUND_TRUTH_KEYS:
            assert key not in event_obj
            assert key not in event_obj["attributes"]

    manifest = json.loads((out / "dataset_manifest.json").read_text(encoding="utf-8"))
    for key in FORBIDDEN_EVENT_GROUND_TRUTH_KEYS:
        assert key not in manifest
    assert "scenarios" not in manifest


def test_agents_do_not_import_ground_truth_and_gt_does_not_import_agents() -> None:
    backend_app = Path(__file__).resolve().parents[1] / "app"
    tx_src = (backend_app / "agents" / "transaction_agent.py").read_text(encoding="utf-8")
    sup_src = (backend_app / "agents" / "support_agent.py").read_text(encoding="utf-8")
    gt_src = (backend_app / "generation" / "ground_truth.py").read_text(encoding="utf-8")
    scn_src = (backend_app / "generation" / "scenarios.py").read_text(encoding="utf-8")

    for src in (tx_src, sup_src):
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "generation" not in alias.name
                    assert "ground_truth" not in alias.name
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert "generation" not in node.module
                assert "ground_truth" not in node.module

    for src in (gt_src, scn_src):
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "agents" not in alias.name
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert "agents" not in node.module


def test_ground_truth_unchanged_when_agents_skipped_or_mocked(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out_normal = tmp_path / "gt_normal"
    out_mocked = tmp_path / "gt_mocked"
    cfg = DatasetGenerationConfig(seed=42, num_accounts=10, num_scenarios=14)

    generate_dataset(cfg, out_normal)

    def _broken_analyze(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("Agent analyze must never be called during dataset generation!")

    monkeypatch.setattr(transaction_agent.TransactionAgent, "analyze", _broken_analyze)
    monkeypatch.setattr(support_agent.SupportAgent, "analyze", _broken_analyze)

    generate_dataset(cfg, out_mocked)

    gt_normal = (out_normal / "ground_truth" / "ground_truth.json").read_text(encoding="utf-8")
    gt_mocked = (out_mocked / "ground_truth" / "ground_truth.json").read_text(encoding="utf-8")
    assert gt_normal == gt_mocked


def test_benchmark_events_load_without_ground_truth_file_and_join_non_destructively(
    tmp_path: Path,
) -> None:
    out = tmp_path / "ds_full"
    generate_dataset(DatasetGenerationConfig(seed=42, num_accounts=10, num_scenarios=14), out)

    events_only_dir = tmp_path / "ds_events_only"
    events_only_dir.mkdir()
    shutil.copy2(out / "events.jsonl", events_only_dir / "events.jsonl")
    assert not (events_only_dir / "ground_truth").exists()

    loaded_events = [
        EventContract.model_validate(json.loads(line))
        for line in (events_only_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(loaded_events) > 0

    # Evaluation joins ground truth using event_id without modifying events
    original_bytes = (events_only_dir / "events.jsonl").read_bytes()
    gt = load_ground_truth(out / "ground_truth" / "ground_truth.json")
    malicious_ids = gt.malicious_event_id_set()
    joined = [
        (evt.event_id, evt.event_id in malicious_ids)
        for evt in loaded_events
    ]
    assert any(is_mal for _, is_mal in joined)
    assert any(not is_mal for _, is_mal in joined)
    assert (events_only_dir / "events.jsonl").read_bytes() == original_bytes
