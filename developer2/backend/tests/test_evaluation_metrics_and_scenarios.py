"""Unit tests for Phase 7 metric calculations, scenario timing, memory metrics, and A/B deltas."""

from __future__ import annotations

from app.benchmark.agent_executor import AgentCoverageSummary
from app.benchmark.context_builder import ContextProvenance
from app.benchmark.results import ReplayTraceRecord, RetrievalTraceMetadata
from app.evaluation.comparison import compare_evaluations
from app.evaluation.config import EvaluationConfig
from app.evaluation.evaluation_engine import evaluate_paired_experiment, evaluate_single_run
from app.evaluation.metrics import compute_classification_metrics
from app.evaluation.prediction_mapper import map_trace_to_prediction
from app.generation.ground_truth import GroundTruthDataset, GroundTruthScenarioRecord
from app.schemas.contracts import BenchmarkMode, SignalContract


def _sig(
    signal_id: str,
    event_id: str,
    account_id: str = "acct_1",
    *,
    severity: str = "high",
    action: str = "step_up_mfa",
) -> SignalContract:
    return SignalContract.model_validate(
        {
            "signal_id": signal_id,
            "agent_id": "transaction_agent",
            "account_id": account_id,
            "event_id": event_id,
            "signal_type": "transaction_unusual_amount",
            "severity": severity,
            "confidence": 0.85,
            "observed_at": "2026-12-05T10:00:00Z",
            "evidence": [{"key": "amount", "value": 3000.0, "description": "High amount"}],
            "related_entities": [
                {
                    "entity_type": "account",
                    "entity_id": account_id,
                    "relationship": "target_account",
                }
            ],
            "recommended_action": action,
        }
    )


def _trace(
    seq: int,
    event_id: str,
    ts: str,
    *,
    account_id: str = "acct_1",
    execution_status: str = "executed",
    signals: list[SignalContract] | None = None,
    retrieval_enabled: bool = False,
    retrieval_status: str = "disabled",
    retrieved_count: int = 0,
    mapped_count: int = 0,
    cross_account_count: int = 0,
) -> ReplayTraceRecord:
    return ReplayTraceRecord(
        run_id="run_test",
        sequence_index=seq,
        event_id=event_id,
        event_timestamp=ts,
        account_id=account_id,
        agent_id="transaction_agent" if execution_status == "executed" else "login_agent",
        execution_status=execution_status,  # type: ignore[arg-type]
        signals=signals or [],
        retrieval=RetrievalTraceMetadata(
            enabled=retrieval_enabled,
            status=retrieval_status,  # type: ignore[arg-type]
            retrieved_count=retrieved_count,
            retrieved_memory_ids=[f"m_{i}" for i in range(retrieved_count)],
            retrieved_namespaces=["SentinelX-Raw-Signals"] if retrieved_count else [],
            query_evidence_keys=["account_id"],
            duration_ms=0.1,
            adapter_version="dev2-mem-v1.0",
        ),
        context_provenance=ContextProvenance(
            prior_same_account_events=seq,
            prior_transactions=0,
            prior_support_events=0,
            prior_mfa_events=0,
            common_context_digest="abc",
            shared_memory_enabled=retrieval_enabled,
            memory_records_retrieved=retrieved_count,
            memory_records_mapped_to_agent=mapped_count,
            cross_account_memory_count=cross_account_count,
        ),
    )


def _coverage(partial: bool = True) -> AgentCoverageSummary:
    return AgentCoverageSummary(
        partial_coverage=partial,
        available_agents=["support_agent", "transaction_agent"],
        unavailable_agents=["device_agent", "login_agent"] if partial else [],
        supported_event_types=["transaction_initiated", "support_ticket"],
        unsupported_event_types=["login_attempt", "device_change"] if partial else [],
    )


def test_classification_metrics_edge_cases_and_no_signal_inflation() -> None:
    # 1. Multiple signals on same event count as 1 TP; low/allow excluded when min=MEDIUM
    t_tp = _trace(
        0,
        "e_tp",
        "2026-12-05T10:00:00Z",
        signals=[
            _sig("s1", "e_tp", severity="high"),
            _sig("s2", "e_tp", severity="critical"),
        ],
    )
    t_benign_low = _trace(
        1,
        "e_tn",
        "2026-12-05T10:01:00Z",
        signals=[_sig("s3", "e_tn", severity="low", action="monitor")],
    )
    t_unsup = _trace(
        2,
        "e_unsup",
        "2026-12-05T10:02:00Z",
        execution_status="unsupported_agent_missing",
    )

    preds = [map_trace_to_prediction(t) for t in (t_tp, t_benign_low, t_unsup)]
    cls_perfect = compute_classification_metrics(preds, {"e_tp", "e_unsup"})
    assert cls_perfect.precision == 1.0
    assert cls_perfect.recall == 1.0
    assert cls_perfect.false_positive_rate == 0.0
    assert cls_perfect.confusion_matrix.tp == 1
    assert cls_perfect.confusion_matrix.tn == 1
    assert cls_perfect.confusion_matrix.excluded_targets == 1
    assert cls_perfect.confusion_matrix.unsupported_events == 1

    # 2. No positive predictions -> precision is None (0/0), recall is 0.0
    t_fn = _trace(0, "e_fn", "2026-12-05T10:00:00Z", signals=[])
    cls_no_pred = compute_classification_metrics([map_trace_to_prediction(t_fn)], {"e_fn"})
    assert cls_no_pred.precision is None
    assert cls_no_pred.recall == 0.0
    assert cls_no_pred.false_positive_rate is None  # fp+tn == 0

    # 3. All false positives (no positive GT targets) -> recall is None, FPR is 1.0
    t_fp = _trace(0, "e_fp", "2026-12-05T10:00:00Z", signals=[_sig("s4", "e_fp")])
    cls_all_fp = compute_classification_metrics([map_trace_to_prediction(t_fp)], set())
    assert cls_all_fp.precision == 0.0
    assert cls_all_fp.recall is None
    assert cls_all_fp.false_positive_rate == 1.0


def test_scenario_timing_before_on_after_ambiguous_and_unevaluable() -> None:
    traces = [
        # Scn 1: detected 1 step BEFORE takeover
        _trace(0, "s1_e0", "2026-12-05T10:00:00Z", signals=[_sig("sig1", "s1_e0")]),
        _trace(1, "s1_e1", "2026-12-05T10:05:00Z", signals=[]),
        # Scn 2: detected ON takeover (0 steps early)
        _trace(2, "s2_e0", "2026-12-05T10:10:00Z", signals=[]),
        _trace(3, "s2_e1", "2026-12-05T10:15:00Z", signals=[_sig("sig2", "s2_e1")]),
        # Scn 3: not detected
        _trace(4, "s3_e0", "2026-12-05T10:20:00Z", signals=[]),
        _trace(5, "s3_e1", "2026-12-05T10:25:00Z", signals=[]),
        # Scn 4: unsupported events only -> unevaluable
        _trace(
            6,
            "s4_e0",
            "2026-12-05T10:30:00Z",
            execution_status="unsupported_agent_missing",
        ),
        # Scn 5: ambiguous takeover point (only 1 malicious event / ambiguous outcome)
        _trace(7, "s5_e0", "2026-12-05T10:40:00Z", signals=[_sig("sig5", "s5_e0")]),
        # Scn 6: benign scenario
        _trace(8, "s6_e0", "2026-12-05T10:50:00Z", signals=[]),
    ]

    gt = GroundTruthDataset(
        dataset_id="ds_timing",
        seed=1,
        generator_version="v1",
        scenarios=[
            GroundTruthScenarioRecord(
                scenario_id="scn_1",
                scenario_type="support_social_engineering",
                account_id="acct_1",
                is_attack=True,
                attack_family="support_social_engineering",
                event_ids=["s1_e0", "s1_e1"],
                malicious_event_ids=["s1_e0", "s1_e1"],
                attack_start_timestamp="2026-12-05T10:00:00Z",
                attack_end_timestamp="2026-12-05T10:05:00Z",
                expected_outcome="fraudulent_transfer_attempted",
            ),
            GroundTruthScenarioRecord(
                scenario_id="scn_2",
                scenario_type="credential_probing_ato",
                account_id="acct_1",
                is_attack=True,
                attack_family="credential_probing_ato",
                event_ids=["s2_e0", "s2_e1"],
                malicious_event_ids=["s2_e0", "s2_e1"],
                attack_start_timestamp="2026-12-05T10:10:00Z",
                attack_end_timestamp="2026-12-05T10:15:00Z",
                expected_outcome="fraudulent_transfer_attempted",
            ),
            GroundTruthScenarioRecord(
                scenario_id="scn_3",
                scenario_type="mfa_fatigue_ato",
                account_id="acct_1",
                is_attack=True,
                attack_family="mfa_fatigue_ato",
                event_ids=["s3_e0", "s3_e1"],
                malicious_event_ids=["s3_e0", "s3_e1"],
                attack_start_timestamp="2026-12-05T10:20:00Z",
                attack_end_timestamp="2026-12-05T10:25:00Z",
                expected_outcome="account_takeover_prevented",
            ),
            GroundTruthScenarioRecord(
                scenario_id="scn_4",
                scenario_type="credential_probing_ato",
                account_id="acct_1",
                is_attack=True,
                attack_family="credential_probing_ato",
                event_ids=["s4_e0"],
                malicious_event_ids=["s4_e0"],
                attack_start_timestamp="2026-12-05T10:30:00Z",
                attack_end_timestamp="2026-12-05T10:30:00Z",
                expected_outcome="fraudulent_transfer_attempted",
            ),
            GroundTruthScenarioRecord(
                scenario_id="scn_5",
                scenario_type="distributed_campaign_ato",
                account_id="acct_1",
                is_attack=True,
                attack_family="distributed_campaign_ato",
                event_ids=["s5_e0"],
                malicious_event_ids=["s5_e0"],
                attack_start_timestamp="2026-12-05T10:40:00Z",
                attack_end_timestamp="2026-12-05T10:40:00Z",
                expected_outcome="ambiguous_outcome",
            ),
            GroundTruthScenarioRecord(
                scenario_id="scn_6",
                scenario_type="legitimate_baseline",
                account_id="acct_1",
                is_attack=False,
                attack_family=None,
                event_ids=["s6_e0"],
                malicious_event_ids=[],
                expected_outcome="benign_allow",
            ),
        ],
    )

    ev = evaluate_single_run(
        run_id="r_timing",
        mode=BenchmarkMode.NO_MEMORY,
        traces=traces,
        ground_truth=gt,
        agent_coverage=_coverage(),
        config=EvaluationConfig(),
    )

    sm = ev.scenario_metrics
    assert sm.total_attack_scenarios == 5
    assert sm.evaluable_attack_scenarios == 4
    assert sm.unevaluable_attack_scenarios == 1
    assert sm.detected_attack_scenarios == 3
    assert sm.attack_detection_rate == 0.75
    assert sm.takeover_evaluable_scenarios == 3
    assert sm.unevaluable_takeover_scenarios == 1
    assert sm.pre_takeover_detected_scenarios == 1
    assert sm.pre_takeover_detection_rate == round(1 / 3, 6)
    assert sm.early_detection_steps_mean == 0.5
    assert sm.early_detection_steps_median == 0.5
    assert sm.detection_latency_seconds_mean == 100.0
    assert sm.earliest_detection_seconds == 0.0
    assert sm.latest_detection_seconds == 300.0
    assert sm.processing_latency_status == "unavailable_event_timestamps_only"


def test_memory_evaluation_distinguishes_retrieval_vs_agent_consumption_and_ab() -> None:
    gt = GroundTruthDataset(
        dataset_id="ds_mem",
        seed=1,
        generator_version="v1",
        scenarios=[
            GroundTruthScenarioRecord(
                scenario_id="scn_m1",
                scenario_type="support_social_engineering",
                account_id="acct_1",
                is_attack=True,
                attack_family="support_social_engineering",
                event_ids=["e1", "e2"],
                malicious_event_ids=["e1", "e2"],
                attack_start_timestamp="2026-12-05T10:00:00Z",
                attack_end_timestamp="2026-12-05T10:10:00Z",
                expected_outcome="fraudulent_transfer_attempted",
            )
        ],
    )

    # no_memory detects e1 only; shared_memory retrieves cross-account (unused) on e1
    # and same-account (consumed) on e2, catching e2 as well.
    traces_a = [
        _trace(0, "e1", "2026-12-05T10:00:00Z", signals=[_sig("sa1", "e1")]),
        _trace(1, "e2", "2026-12-05T10:10:00Z", signals=[]),
    ]
    traces_b = [
        _trace(
            0,
            "e1",
            "2026-12-05T10:00:00Z",
            signals=[_sig("sb1", "e1")],
            retrieval_enabled=True,
            retrieval_status="retrieved_with_records",
            retrieved_count=1,
            mapped_count=0,
            cross_account_count=1,
        ),
        _trace(
            1,
            "e2",
            "2026-12-05T10:10:00Z",
            signals=[_sig("sb2", "e2")],
            retrieval_enabled=True,
            retrieval_status="retrieved_with_records",
            retrieved_count=1,
            mapped_count=1,
            cross_account_count=0,
        ),
    ]

    report_1 = evaluate_paired_experiment(
        report_id="rep_1",
        experiment_id="exp_1",
        dataset_id="ds_mem",
        dataset_sha256="a" * 64,
        run_a_id="ra",
        traces_a=traces_a,
        run_b_id="rb",
        traces_b=traces_b,
        ground_truth=gt,
        agent_coverage=_coverage(),
    )
    report_2 = evaluate_paired_experiment(
        report_id="rep_1",
        experiment_id="exp_1",
        dataset_id="ds_mem",
        dataset_sha256="a" * 64,
        run_a_id="ra",
        traces_a=traces_a,
        run_b_id="rb",
        traces_b=traces_b,
        ground_truth=gt,
        agent_coverage=_coverage(),
        generated_at=report_1.generated_at,
    )
    assert report_1.model_dump(mode="json") == report_2.model_dump(mode="json")

    sm_mem = report_1.shared_memory_evaluation.memory_metrics
    assert sm_mem.total_retrieval_queries == 2
    assert sm_mem.queries_with_records == 2
    assert sm_mem.retrieval_success_rate == 1.0
    assert sm_mem.cross_account_retrieval_count == 1
    assert sm_mem.retrievals_with_usable_context == 1
    assert sm_mem.cross_account_consumed_by_agent_count == 0

    deltas = {d.metric_name: d for d in compare_evaluations(
        report_1.no_memory_evaluation, report_1.shared_memory_evaluation
    )}
    assert deltas["recall"].status == "improved"
    assert deltas["recall"].absolute_difference == 0.5
    assert deltas["precision"].status == "unchanged"
    # Baseline retrieval_success_rate is None -> not_comparable
    assert deltas["retrieval_success_rate"].status == "not_comparable"
