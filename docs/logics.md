# SentinelX — Developer 1 Detection, Memory, Correlation, Verification & Scoring Logics

This document describes the exact deterministic rules, thresholds, memory governance, and scoring formulas implemented across Developer 1's backend services.

---

## 1. End-to-End Intelligence Pipeline

```mermaid
flowchart TD
    E["Inbound Canonical Events (EventContract)"] --> LA["LoginAgent (login_agent)"]
    E --> DA["DeviceAgent (device_agent)"]
    LA -->|"SignalContract[]"| RS["SentinelX-Raw-Signals (status: provisional)"]
    DA -->|"SignalContract[]"| RS
    LA --> CE["CorrelationEngine (BFS within window_minutes)"]
    DA --> CE
    CP["SentinelX-Confirmed-Patterns (status: verified)"] -.->|"pattern_match context"| DA
    CP -.->|"confirmed_pattern_match"| CE
    CE -->|"CorrelationCandidate (verification_status: unverified)"| VS["VerificationService (sentinelx-verify-v2.0)"]
    VS -->|"verified (idempotent write)"| CP
    VS -->|"provisional / rejected / insufficient_evidence"| NO["No Confirmed Pattern Created"]
    CE --> RSE["RiskScoringEngine (sentinelx-risk-v2.0)"]
    CP -.->|"MATCHED_CONFIRMED_PATTERN bonus"| RSE
    RSE --> RA["RiskAssessment (0-100, risk_band, reason_codes, recommendation)"]
```

---

## 2. Shared Determinism & Deduplication Guarantees

Implemented in [`backend/app/agents/common.py`](../backend/app/agents/common.py):
- **Deterministic IDs:** `deterministic_id(prefix, *parts)` computes `f"{prefix}_{sha256('|'.join(parts))[:12]}"`, ensuring repeated evaluations over the same inputs produce identical IDs (`sig_*`, `mem_raw_*`, `corr_*`, `dec_*`, `pat_*`, `risk_*`).
- **Per-Event Deduplication:** `dedupe_signals_for_event` enforces uniqueness on `(event_id, signal_type)` so re-analyzing an event never emits duplicate signals.
- **Chronological Batch Processing:** Both `LoginAgent.analyze_batch` and `DeviceAgent.analyze_batch` sort incoming events by `(event_timestamp, event_id)` and accumulate prior events into rolling history as each event is evaluated.

---

## 3. Login Agent Logics (`LoginAgent`)

Source: [`backend/app/agents/login_agent.py`](../backend/app/agents/login_agent.py)

Only evaluates events where `event_type == "login_attempt"`. Login outcome is normalized from `attributes.outcome` (`failure` for `fail|failed|failure|denied|invalid`, `success` for `success|succeeded|passed|ok`).

### Configurable Thresholds (`LoginAgentConfig`)
| Setting / Env Var | Default | Meaning |
|---|---|---|
| `LOGIN_FAILED_THRESHOLD` | `3` | Minimum failed logins in window before burst/post-failure alerts fire |
| `LOGIN_FAILED_WINDOW_MINUTES` | `15` | Lookback window for failed login bursts |
| `LOGIN_GEO_WINDOW_MINUTES` | `120` | Lookback window for reliable country transitions |
| `min_history_for_time_baseline` | `4` | Minimum prior successful logins required before evaluating unusual UTC hours |
| `unusual_hour_margin_hours` | `4` | Minimum circular UTC hour deviation required to flag unusual login time |

### Rules Evaluated
1. **`multiple_failed_login_attempts`**
   - **Condition:** Current login is `failure` and `(prior_failures_in_window + 1) >= failed_login_threshold`.
   - **Severity / Action:** `high` if `>= threshold + 1`, else `medium`. Action `temporary_lock` if `>= threshold + 2`, else `step_up_mfa`.
   - **Confidence:** `min(0.95, 0.72 + 0.07 * (total_failures - threshold))`.
2. **`login_success_after_failures`**
   - **Condition:** Current login is `success` and `prior_failures_in_window >= failed_login_threshold`.
   - **Severity / Action:** `high` / `step_up_mfa`.
   - **Confidence:** `min(0.96, 0.80 + 0.05 * (prior_failures - threshold))`.
3. **`login_unfamiliar_ip`**
   - **Condition:** `ip_address` is non-null, account already has `>= 1` prior login with an IP (`known_ips`), and `event.ip_address not in known_ips`.
   - **Severity / Action / Confidence:** `low` / `monitor` / `0.45` (explicitly treats a new IP alone as informational, not malicious).
4. **`login_unfamiliar_device`**
   - **Condition:** `device_id` is non-null, account already has `>= 1` prior login with a device (`known_devices`), and `event.device_id not in known_devices`.
   - **Severity / Action / Confidence:** `low` / `monitor` / `0.48`.
5. **`login_geo_inconsistency`**
   - **Condition:** Current event and a prior login within `geo_window_minutes` both have non-empty `attributes.geo_country`, neither has `attributes.location_reliable == false`, and their country codes differ. Never invents geolocation from IPs.
   - **Severity / Action / Confidence:** `high` / `step_up_mfa` / `0.86`.
6. **`login_unusual_hour`**
   - **Condition:** Account has `>= 4` prior successful logins and `min(circular_hour_distance(current_utc_hour, hist_hour)) >= 4`.
   - **Severity / Action / Confidence:** `low` / `monitor` / `0.42`.

---

## 4. Device Agent Logics (`DeviceAgent`)

Source: [`backend/app/agents/device_agent.py`](../backend/app/agents/device_agent.py)

Evaluates `login_attempt`, `device_change`, `mfa_challenge`, `password_reset`, and `transaction_initiated` events when `device_id` or `attributes.device_fingerprint` is present (safely returns `[]` if missing).

### Configurable Thresholds (`DeviceAgentConfig`)
| Setting / Env Var | Default | Meaning |
|---|---|---|
| `DEVICE_MULTI_ACCOUNT_THRESHOLD` | `2` | Distinct accounts sharing one device before flagging reuse |
| `DEVICE_RAPID_CHANGE_THRESHOLD` | `2` | `device_change` count (or `threshold + 1` distinct devices) in window |
| `DEVICE_RAPID_CHANGE_WINDOW_MINUTES` | `30` | Lookback window for rapid device switching |

### Rules Evaluated
1. **`device_first_seen`**
   - **Condition:** `device_key` has not been seen before for `account_id`, AND either the account already has `>= 1` prior device OR `event_type == "device_change"` / `device_trust_state == "unregistered"`. (Prevents false positives on a new account's clean initial login.)
   - **Severity / Action / Confidence:** `low` / `monitor` / `0.42`.
2. **`device_fingerprint_mismatch`**
   - **Condition:** Existing `device_id` reports a non-empty `attributes.device_fingerprint` that differs from previously observed fingerprints on that `device_id`.
   - **Severity / Action / Confidence:** `high` / `step_up_mfa` / `0.84`.
3. **`device_multi_account_reuse`**
   - **Condition:** Distinct `account_id`s linked to `device_key` across global history `>= multi_account_threshold`.
   - **Severity / Action:** `critical` / `escalate_review` when `>= threshold + 1`, else `high` / `step_up_mfa`.
   - **Confidence:** `min(0.95, 0.76 + 0.07 * (len(linked_accounts) - threshold))`.
4. **`device_suspicious_reuse`**
   - **Condition:** `device_key` appears in `related_entities` of prior `high` or `critical` signals (`prior_suspicious_signals`).
   - **Severity / Action / Confidence:** `high` / `escalate_review` / `0.85`.
5. **`rapid_device_switching`**
   - **Condition:** Within `rapid_device_window_minutes`, the account logged `>= rapid_device_change_threshold` `device_change` events OR used `>= rapid_device_change_threshold + 1` distinct devices.
   - **Severity / Action / Confidence:** `high` / `step_up_mfa` / `0.81`.
6. **`device_confirmed_pattern_match`**
   - **Condition:** `device_key` is present in `related_identifiers.device_ids` of any verified record in `SentinelX-Confirmed-Patterns`.
   - **Severity / Action / Confidence:** `critical` / `temporary_lock` / `max(0.85, top_pattern.confidence)`.

---

## 5. Collective Memory Governance

Sources: [`backend/app/memory/mock_adapter.py`](../backend/app/memory/mock_adapter.py), [`backend/app/memory/meko_adapter.py`](../backend/app/memory/meko_adapter.py), [`backend/app/schemas/intelligence.py`](../backend/app/schemas/intelligence.py)

1. **Two Isolated Datapacks:**
   - `SentinelX-Raw-Signals`: Stores provisional agent observations (`status: "provisional"`), deduplicated by `memory_id` or `signal_id`.
   - `SentinelX-Confirmed-Patterns`: Stores verified patterns (`status: "verified"`, `verification_result: "verified"`), deduplicated by `pattern_id` or `sorted(source_signal_ids)`.
2. **Sensitive Data Prevention:** `RawSignalMemoryRecord` rejects evidence keys matching `password`, `raw_password`, `secret`, `api_key`, `access_token`, `refresh_token`, `session_token`, `card_number`, `cvv`, `ssn`, or `private_key`.
3. **Adapter Selection:** `resolve_memory_adapter` defaults to `MockMemoryAdapter` (SQLite-backed) when `MEMORY_PROVIDER=mock` or when Meko SDK/credentials are absent and `MEMORY_FALLBACK_TO_MOCK=true`.

---

## 6. Signal Correlation Logic (`CorrelationEngine`)

Source: [`backend/app/services/correlation.py`](../backend/app/services/correlation.py)

1. Deduplicates input signals by `signal_id` and sorts by `(observed_at, signal_id)`.
2. Forms an undirected graph edge between `(sig_i, sig_j)` **only if**:
   - `sig_j.observed_at - sig_i.observed_at <= timedelta(minutes=window_minutes)` (`CORRELATION_WINDOW_MINUTES`, default `60`), **and**
   - At least one non-empty dimension matches: `same_account`, `same_device`, `same_ip`, or `shared_related_entity` (e.g., matching `session` or `ticket`). Missing/null IDs never match.
3. Extracts connected components via BFS.
4. Matches each component's accounts, devices, and IPs against `SentinelX-Confirmed-Patterns` (`confirmed_pattern_match`).
5. **Filtering:** Single isolated signals without a confirmed-pattern match go to `uncorrelated_signal_ids` (never grouped merely for occurring close in time).
6. **Confidence:** `min(0.98, max(0.20, mean_signal_confidence * 0.82 + min(0.20, 0.06 * len(dimensions))))`.
7. Every emitted `CorrelationCandidate` starts with `verification_status: "unverified"`.

---

## 7. Verification Logic (`VerificationService`)

Source: [`backend/app/services/verification.py`](../backend/app/services/verification.py) (`sentinelx-verify-v2.0`)

Deterministic outcome precedence:
1. **No Source Signals:** If `candidate.source_signal_ids` resolves to zero signals → `insufficient_evidence` (`NO_SOURCE_SIGNALS`).
2. **Idempotent Exact Match:** If `SentinelX-Confirmed-Patterns` already has a pattern with the exact same `sorted(source_signal_ids)` → `verified` with `created_new_pattern=False` (reuses existing pattern, avoids duplicates).
3. **Benign Rejection (`rejected`):** If all signals are `severity == "low"`, `max_confidence < 0.50`, no matched external confirmed patterns, and no high-risk signal types → `rejected` (`BENIGN_NOVELTY_ONLY`). No pattern created.
4. **Verification Rules (any match promotes to `verified`):**
   - `MULTI_AGENT_CORROBORATED`: `>= 2` distinct agents, `>= 1` `high`/`critical` signal, and `mean_confidence >= 0.70`.
   - `CONFIRMED_PATTERN_CORROBORATED`: Matches a *different* prior pattern in `SentinelX-Confirmed-Patterns` plus an active `medium`/`high`/`critical` signal with `max_confidence >= 0.65`.
   - `CRITICAL_ATTACK_CHAIN`: `>= 1` `high`/`critical` signal in `{login_success_after_failures, login_geo_inconsistency, device_fingerprint_mismatch, device_multi_account_reuse, device_suspicious_reuse, device_confirmed_pattern_match, rapid_device_switching}`, corroborated by `>= 2` distinct signal types or `>= 1` `medium+` historical record in `SentinelX-Raw-Signals`, with `mean_confidence >= 0.72`.
5. **Fallback Non-Verified Outcomes:**
   - `< 2` signals and no corroborating raw history → `insufficient_evidence` (`SINGLE_SOURCE_UNCORROBORATED`).
   - Otherwise → `provisional` (`CORROBORATION_BELOW_VERIFICATION_THRESHOLD`).
6. **Pattern Creation:** Only when `outcome == "verified"` and no existing pattern matches `sorted(source_signal_ids)` does `VerificationService` create a new `ConfirmedPatternMemoryRecord` preserving `source_signal_ids`, `source_event_ids`, `related_identifiers`, `verification_method`, and `provenance`, leaving original raw signals untouched (`status: "provisional"`).

---

## 8. Deterministic Risk Scoring Formula (`RiskScoringEngine`)

Source: [`backend/app/services/risk_scoring.py`](../backend/app/services/risk_scoring.py) (`sentinelx-risk-v2.0`)

1. **Double Deduplication:** Deduplicates by `signal_id`, then keeps only the first per `(signal_type, event_id)`, and finally retains `max(weight * confidence)` per `reason_code` so duplicate signals never inflate the score.
2. **Base Weights (`_SIGNAL_RULE_SPECS`):**
   | Signal Type | Reason Code | Max Weight |
   |---|---|---|
   | `login_success_after_failures` | `SUCCESS_AFTER_FAILED_LOGINS` | `28.0` |
   | `device_suspicious_reuse` | `DEVICE_SUSPICIOUS_REUSE` | `28.0` |
   | `device_fingerprint_mismatch` | `DEVICE_FINGERPRINT_CHANGE` | `26.0` |
   | `device_multi_account_reuse` | `DEVICE_REUSE_ACROSS_ACCOUNTS` | `26.0` |
   | `login_geo_inconsistency` | `IMPOSSIBLE_TRAVEL` | `24.0` |
   | `multiple_failed_login_attempts` | `MULTIPLE_FAILED_LOGINS` | `22.0` |
   | `rapid_device_switching` | `RAPID_DEVICE_CHANGES` | `22.0` |
   | `device_confirmed_pattern_match` | `MATCHED_CONFIRMED_PATTERN` | `30.0` |
   | `login_unfamiliar_device` / `device_first_seen` | `UNFAMILIAR_DEVICE` | `10.0` |
   | `login_unfamiliar_ip` | `UNFAMILIAR_IP_LOGIN` | `8.0` |
   | `login_unusual_hour` | `UNUSUAL_LOGIN_HOUR` | `8.0` |
   | *(fallback for other signals)* | `SIGNAL_<UPPER_TYPE>` | `low: 8, medium: 16, high: 25, critical: 34` |
3. **Cross-Signal & Memory Bonuses:**
   - `SHARED_SUSPICIOUS_IP`: `+10.0` when correlation includes `same_ip` across `>= 2` signals.
   - `MULTI_AGENT_CORROBORATION`: `+10.0` when `>= 2` distinct agents emit `>= 1` `medium`/`high`/`critical` signal.
   - `MATCHED_CONFIRMED_PATTERN`: `max(existing, 22.0 * max_matched_pattern_confidence)` when confirmed patterns match.
4. **Score Clamping & Band Mapping:**
   - `risk_score = round(min(100.0, max(0.0, sum(components.values()))), 2)`
   - `0.00 – 24.99` → `low` (`allow` if `< 10.0`, else `monitor`)
   - `25.00 – 49.99` → `medium` (`monitor` if `< 38.0`, else `step_up_mfa`)
   - `50.00 – 74.99` → `high` (`step_up_mfa`)
   - `75.00 – 100.00` → `critical` (`escalate_review` if `< 85.0`, else `temporary_lock`)

---

## 9. Worked Example (`backend/fixtures/agent_scenarios.json` → `suspicious_ato_sequence`)

1. **History:** `acct_ato_100` previously logged in from `dev_trusted_100` (`198.51.100.20`, `US`), while `acct_ato_999` failed a login from `dev_shared_rogue_77` (`203.0.113.77`).
2. **Events (`evt_ato_fail_1..3`, `evt_ato_success_4`):**
   - `LoginAgent` emits `login_unfamiliar_ip`, `login_unfamiliar_device` (`low`), `multiple_failed_login_attempts` on failure #3 (`medium`), then on `evt_ato_success_4` emits `login_success_after_failures` (`high`) and `login_geo_inconsistency` (`US -> DE`, `high`).
   - `DeviceAgent` emits `device_first_seen` (`low`), `device_multi_account_reuse` (`high`, shared with `acct_ato_999`), and `device_suspicious_reuse` (`high`).
3. **Raw Memory:** All generated signals write as `status: "provisional"` into `SentinelX-Raw-Signals`.
4. **Correlation:** `CorrelationEngine` connects all signals via `same_account`, `same_device`, and `same_ip` within `60` minutes into 1 `unverified` candidate.
5. **Verification:** Multi-agent `high` corroboration (`login_agent` + `device_agent`, mean confidence `>= 0.70`) satisfies `MULTI_AGENT_CORROBORATED` + `CRITICAL_ATTACK_CHAIN` → promotes a new `verified` pattern into `SentinelX-Confirmed-Patterns`.
6. **Risk Score:** Max weighted rule components + `SHARED_SUSPICIOUS_IP` (`+10`) + `MULTI_AGENT_CORROBORATION` (`+10`) exceed `100`, clamping cleanly at **`100.0`** (`critical` / `temporary_lock`).
