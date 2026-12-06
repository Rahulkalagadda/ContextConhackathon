# TrailGuard A/B Evaluation Report — `eval_b22154ae_exp_b4a686a213`

## 1. Executive Summary
- **Experiment ID:** `exp_b4a686a213`
- **Dataset:** `generated` (`sha256: 0f85c94c816d474119e1d669d2bbc1e8e1340964defe8e889db4b6a036529d1a`)
- **Evaluation Version:** `dev2-eval-v1.0`
- **Coverage Status:** `partial_coverage`
- **Ground-Truth Integrity:** `verified`

## 2. Experiment Configuration
- `min_alert_severity`: `medium`
- `allow_action_excluded`: `True`
- `no_memory` Run ID: `run_no_memory_84fd4b0a82`
- `shared_memory` Run ID: `run_shared_memory_477e130afb`

## 3. Dataset Description
- Supported Events Evaluated: `68`
- Unsupported Events Excluded: `68`
- Total Attack Scenarios: `15` (Evaluable: `15`)

## 4. Evaluation Methodology
- Event-level unit: `executed_event_binary_classification`
- Scenario-level unit: `scenario_binary_detection_and_takeover_timing`
- Takeover point rule: `final_chronological_malicious_event_min_2_steps`

## 5. No-Memory Results
- Precision: `1.0`
- Recall: `0.822222`
- False Positive Rate: `0.0`
- Attack Detection Rate: `0.933333`
- Pre-Takeover Detection Rate: `0.923077`

## 6. Shared-Memory Results
- Precision: `1.0`
- Recall: `0.888889`
- False Positive Rate: `0.0`
- Attack Detection Rate: `0.933333`
- Pre-Takeover Detection Rate: `0.923077`

## 7. A/B Comparison
| Metric | no_memory | shared_memory | Abs Diff | Rel % | Status |
|---|---:|---:|---:|---:|---|
| `precision` | 1.0 | 1.0 | 0.0 | 0.0 | `unchanged` |
| `recall` | 0.822222 | 0.888889 | 0.066667 | 8.1082 | `improved` |
| `false_positive_rate` | 0.0 | 0.0 | 0.0 | N/A (null) | `unchanged` |
| `attack_detection_rate` | 0.933333 | 0.933333 | 0.0 | 0.0 | `unchanged` |
| `pre_takeover_detection_rate` | 0.923077 | 0.923077 | 0.0 | 0.0 | `unchanged` |
| `early_detection_steps_mean` | 2.3333 | 2.3333 | 0.0 | 0.0 | `unchanged` |
| `detection_latency_seconds_mean` | 360.0 | 360.0 | 0.0 | 0.0 | `unchanged` |
| `retrieval_success_rate` | N/A (null) | 0.5 | N/A (null) | N/A (null) | `not_comparable` |
| `retrievals_with_usable_context` | 0 | 30 | 30.0 | N/A (null) | `improved` |
| `true_positives` | 37 | 40 | 3.0 | 8.1081 | `improved` |
| `false_positives` | 0 | 0 | 0.0 | N/A (null) | `unchanged` |
| `false_negatives` | 8 | 5 | -3.0 | -37.5 | `improved` |
| `true_negatives` | 23 | 23 | 0.0 | 0.0 | `unchanged` |
| `actionable_signal_count` | 75 | 87 | 12.0 | 16.0 | `not_comparable` |

## 8. Confusion Matrices (Event-Level)
- **no_memory:** TP=37, FP=0, TN=23, FN=8 (Excluded: 68)
- **shared_memory:** TP=40, FP=0, TN=23, FN=5 (Excluded: 68)

## 9. Detection Timing
- `no_memory` Early Steps (Mean / Median): 2.3333 / 1.5
- `shared_memory` Early Steps (Mean / Median): 2.3333 / 1.5
- `no_memory` Event-Time Latency Mean (s): 360.0
- `shared_memory` Event-Time Latency Mean (s): 360.0
- Processing Latency Status: `unavailable_event_timestamps_only`

## 10. Memory Retrieval Analysis
- `shared_memory` Queries: `68`, Hits with Records: `34` (Rate: `0.5`)
- Retrievals with Usable Agent Context: `30`
- Cross-Account Retrievals Logged: `27` (Consumed by Agent: `0`)

## 11. Agent Coverage
- Available Agents: `support_agent, transaction_agent`
- Unavailable Agents: `device_agent, login_agent`
- Unevaluable Attack Scenarios: `0`

## 12. Limitations
- Partial agent coverage: only transaction_agent and support_agent executed (unavailable: device_agent, login_agent).
- Cross-account memory boundary: InMemoryExperimentAdapter retrieves grounded cross-account matches and logs them in retrieval audit metadata, but existing TransactionAgent filters prior_suspicious_signals by matching account_id and SupportAgent does not consume prior_suspicious_signals.
- Processing latency is unavailable from event-timestamp traces; reported latency reflects event-time delta from attack_start_timestamp to first detection.
- Evaluation uses synthetic dataset scenarios and does not claim production banking-grade fraud accuracy.

## 13. Conclusion
Results reflect deterministic replay under the observed agent coverage and synthetic ground truth without exaggeration or manual score adjustments.
