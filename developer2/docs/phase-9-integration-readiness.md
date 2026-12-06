# TrailGuard Phase 9 — Integration Readiness & Data-Flow Specification (Developer 2)

## 1. Current Developer 2 Architecture

Developer 2 is implemented as a standalone vertical under `developer2/` with zero runtime coupling to Developer 1 (`backend/`, `frontend/`) and read-only reliance on root frozen schemas under `contracts/`.

- **Backend Service (`developer2/backend/`):** Python 3.13+, FastAPI, Pydantic v2, SQLAlchemy 2.x, SQLite (`developer2/backend/trailguard_dev2.db`), served at `http://127.0.0.1:8002`.
- **Frontend Application (`developer2/frontend/`):** React 19, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Recharts, served at `http://127.0.0.1:3002` with explicit CORS configuration in `app/core/config.py`.
- **Synthetic Data & Reports (`developer2/fixtures/`):**
  - Canonical dataset `developer2/fixtures/generated/` (`events.jsonl`, `dataset_manifest.json`, `scenario_summary.json`, isolated `ground_truth/ground_truth.json`).
  - Exported evaluation reports under `developer2/fixtures/reports/`.
- **Database Isolation:** Uses dedicated SQLite tables (`dev2_investigations`, `dev2_decision_audits`, `dev2_benchmark_runs`, `dev2_benchmark_experiments`, `dev2_benchmark_traces`, `dev2_evaluation_reports`, `dev2_service_metadata`) with zero access to Developer 1's runtime store.

---

## 2. Verified Developer 2 Data Flows

### 2.1 Benchmark Replay & Evaluation Flow (Verified)

```text
Synthetic Events (developer2/fixtures/generated/events.jsonl)
  -> Dataset Loader (app/benchmark/dataset_loader.py)  [rejects ground_truth access]
  -> Replay Engine + BenchmarkAgentExecutor (TransactionAgent, SupportAgent)
       |- Mode: no_memory       -> retrieval disabled
       |- Mode: shared_memory   -> InMemoryExperimentAdapter / FixtureMemoryAdapter
  -> Emitted SignalContract records + ContextProvenance + ReplayTraceRecord
  -> Persisted BenchmarkRun / Paired Experiment (SQLite)
  -> EvaluationService (app/evaluation/evaluation_engine.py)
       -> GroundTruthLoader (reads ground_truth/ground_truth.json ONLY here)
       -> Classification, Scenario Timing, Memory Consumption, Partial Coverage Metrics
  -> Persisted EvaluationReportPayload (SQLite + JSON/CSV/Markdown artifacts)
  -> Frontend Benchmark Lab (/benchmarks, /runs/:id, /experiments/:id, /evaluations/:id)
```

### 2.2 Investigation Workspace Flow (Verified)

```text
Events / Signals / Investigation Payloads
  -> POST / PUT / GET /api/v1/investigations*
  -> InvestigationService + EvidenceService (resolves local events; keeps missing signal stores explicit)
  -> SQLite dev2_investigations
  -> Investigation Workspace UI (/investigations, /investigations/:investigationId)
```

### 2.3 Decision Audit Flow (Verified)

```text
Decision Trace Payload (trace_id, event_ids, signal_ids, memory_refs, score_components)
  -> POST / GET /api/v1/audits*  [PUT/PATCH/DELETE return 405 Method Not Allowed]
  -> AuditService + EvidenceService
  -> SQLite dev2_decision_audits
  -> Decision Audit UI (/audit, /audit/:traceId) [read-only, zero mutation controls]
```

---

## 3. Existing Developer 2 API Boundaries

| Domain | Endpoints | Behavior & Guarantees |
|---|---|---|
| Service Health & Metadata | `GET /health`, `GET /api/v1/info` | Confirms DB connectivity, loaded root schemas, environment, port (`8002`), request ID propagation (`X-Request-ID`). |
| Domain Agents | `POST /api/v1/agents/transaction/analyze`, `POST /api/v1/agents/support/analyze` | Stateless/context-injected deterministic rule evaluation returning validated `SignalContract` lists. |
| Investigations | `GET /api/v1/investigations`, `POST /api/v1/investigations`, `GET /api/v1/investigations/{id}`, `PUT /api/v1/investigations/{id}`, `GET /api/v1/investigations/{id}/detail` | Strict `InvestigationContract` validation, filtering/pagination, duplicate `409`, invalid enum `422`, evidence availability status (`resolved`, `partial`, `not_found`, `source_unavailable`). |
| Decision Audits | `GET /api/v1/audits`, `POST /api/v1/audits`, `GET /api/v1/audits/{trace_id}`, `GET /api/v1/audits/{trace_id}/detail` | Strict append-only semantics (`405` on update/delete), distinguishes `SentinelX-Raw-Signals` vs `SentinelX-Confirmed-Patterns` memory refs. |
| Benchmark Replay | `GET /api/v1/benchmarks/datasets`, `GET /api/v1/benchmarks/evaluation-datasets`, `GET /api/v1/benchmarks/runs`, `POST /api/v1/benchmarks/runs`, `POST /api/v1/benchmarks/compare`, `GET /api/v1/benchmarks/runs/{run_id}`, `GET /api/v1/benchmarks/runs/{run_id}/results`, `GET /api/v1/benchmarks/experiments/{id}` | Deterministic A/B replay, SHA-256 `replay_output_hash`, explicit `AgentCoverageSummary`, paginated trace records. |
| Evaluation & Exports | `POST /api/v1/benchmarks/experiments/{id}/evaluate`, `GET /api/v1/benchmarks/experiments/{id}/evaluation`, `GET /api/v1/benchmarks/evaluations`, `GET /api/v1/benchmarks/evaluations/{id}`, `GET /api/v1/benchmarks/evaluations/{id}/export?format=json|csv|markdown` | Ground-truth join isolated strictly to evaluation; `null` preserved on undefined/inapplicable metrics; deterministic report exports. |

---

## 4. Frozen Contract Dependencies

Developer 2 enforces round-trip validation against all five frozen schemas in `contracts/` (never modified):

- `contracts/event.schema.json` -> `EventContract`
- `contracts/signal.schema.json` -> `SignalContract`
- `contracts/investigation.schema.json` -> `InvestigationContract`
- `contracts/audit.schema.json` -> `AuditContract`
- `contracts/benchmark.schema.json` -> `BenchmarkContract`

All contracts enforce `additionalProperties: false`, strict UTC `Z`-suffixed timestamps (`YYYY-MM-DDTHH:MM:SSZ`), finite bounded numerics (rejecting `NaN`/`Inf`), and canonical enums.

---

## 5. Transaction Agent Input / Output Requirements

- **Implementation:** `developer2/backend/app/agents/transaction_agent.py`
- **Handled Event Type:** `transaction_initiated` (other event types safely return `[]`).
- **Inputs:**
  - `EventContract` (`attributes.amount`, `currency`, `beneficiary_id`, optional `account_balance`).
  - Optional `TransactionContext` (`baseline_avg_amount`, `known_beneficiaries`, `recent_transactions`, `recent_events`, `prior_suspicious_signals`).
- **Deterministic Rules (5):**
  1. `transaction_unusual_amount` (`>= 2500.00` or `>= 3.0x` baseline when `>= 100.00`).
  2. `transaction_velocity_spike` (`>= 3` transactions within `15` minutes on same account).
  3. `transaction_new_beneficiary` (unseen `beneficiary_id` compared to `known_beneficiaries` / prior completed transactions).
  4. `transaction_after_suspicious_activity` (within `60` minutes of prior suspicious signals or `password_reset` on same account).
  5. `transaction_high_risk_combination` (combinations of new beneficiary + unusual amount + velocity + prior suspicious activity/reset).
- **Outputs:** Deterministic deduplicated `list[SignalContract]` sorted consistently. Does **not** set authoritative account risk score or read ground truth.

---

## 6. Support Agent Input / Output Requirements

- **Implementation:** `developer2/backend/app/agents/support_agent.py`
- **Handled Event Types:** `support_ticket`, `password_reset`, `mfa_challenge`.
- **Inputs:**
  - `EventContract` (`attributes` including recovery request flags, social-engineering booleans, `reported_mfa_fatigue`, support channel metadata).
  - Optional `SupportContext` (`recent_support_events`, `recent_mfa_events`, `established_support_channels`, `known_device_ids`, `known_ip_addresses`, `recent_mfa_count`).
- **Deterministic Rules (5):**
  1. `support_repeated_recovery_requests` (`>= 3` recovery actions within `30` minutes).
  2. `support_channel_change_anomaly` (unseen support channel / device / IP).
  3. `support_social_engineering_indicators` (explicit structured flags: `urgent_access_request`, `bypass_mfa_requested`, `identity_verification_failed`, `agent_impersonation_reported`, `recovery_code_requested`).
  4. `support_mfa_fatigue` (`reported_mfa_fatigue=True` or `>= 5` MFA challenges within `10` minutes).
  5. `support_high_risk_combination` (multi-signal combinations within `60` minutes).
- **Outputs:** Deterministic deduplicated `list[SignalContract]`. Does **not** consume `prior_suspicious_signals`, set authoritative risk scores, or access ground truth.

---

## 7. Memory Adapter Integration Requirements

- **Protocol:** `app/benchmark/memory/base.py` (`MemoryAdapter` abstract protocol) and `app/benchmark/memory/models.py` (`MemoryRecord`, `MemoryQuery`, `MemoryWriteRequest`).
- **Namespace Separation:**
  - `SentinelX-Raw-Signals`: unverified operational signals recorded during execution.
  - `SentinelX-Confirmed-Patterns`: vetted/confirmed historical patterns (raw signals are **never** auto-promoted to confirmed patterns).
- **Leakage Controls:** `MemoryRecord` explicitly validates and rejects any ground-truth / attack / campaign label attributes or evidence keys.
- **Developer 1 Handshake Needed:** A Developer 1-backed `MemoryAdapter` implementation can replace/complement `InMemoryExperimentAdapter` cleanly behind the existing protocol without altering Transaction/Support Agent rules or replay engine invariants.

---

## 8. Authoritative Risk Engine Ownership Boundary

- Developer 1 owns **Correlation**, **Verification**, and the **Authoritative Deterministic Risk Engine**.
- Developer 2 agents (`transaction_agent`, `support_agent`) emit domain `SignalContract` alerts with confidence and suggested `recommended_action`, **not** final account-level `risk_score`, `risk_band`, or authoritative `InvestigationContract` creation.
- Developer 2 persistence (`dev2_investigations`, `dev2_decision_audits`) stores and serves Investigation and Decision Audit records via schema-validated APIs once produced.

---

## 9. Investigation and Decision Audit Integration Requirements

- **Investigation Lifecycle:** Developer 1 Risk Engine / Correlation pushes new or updated investigations to `POST /api/v1/investigations` (or consumes a unified backend DB in integrated deployment). Analyst status transitions (`open`, `monitoring`, `escalated`, `resolved`, `dismissed`) occur via `PUT /api/v1/investigations/{id}`.
- **Audit Lifecycle:** Risk Engine emits immutable audit records to `POST /api/v1/audits` capturing `trace_id`, `event_ids`, `signal_ids`, `memory_refs`, `score_components`, `rule_version`, `recommendation`, and `created_at`.
- **Evidence Resolution:** Currently `EvidenceService` resolves `events` from the configured `events.jsonl` fixture (`DEV2_EVENTS_FIXTURE_PATH`), while signal lookup returns unavailable unless `DEV2_SIGNALS_FIXTURE_PATH` is supplied. Integrated deployment needs a shared Signal & Event evidence lookup adapter backed by the unified store.

---

## 10. Benchmark Replay Integration Requirements

- `BenchmarkAgentExecutor` (`app/benchmark/agent_executor.py`) accepts `external_adapters: dict[EventType, ExternalEventAgentAdapter]`.
- When `login_agent` (`login_attempt`) and `device_agent` (`device_change`) adapters are registered:
  - `AgentCoverageSummary.partial_coverage` transitions from `True` to `False`.
  - `require_all_agents=True` runs succeed cleanly.
  - Evaluation computes precision, recall, FPR, and scenario timing across all 136 events (100% event coverage vs 68/136 under partial coverage).

---

## 11. Cross-Account Campaign Detection Limitations (Current Honest Boundary)

- **Observed Fact:** During Phase 9 evaluation on `generated` (`136` events), `InMemoryExperimentAdapter` retrieved `27` cross-account memory matches (`cross_account_retrieval_count = 27`), `30` retrievals mapped to usable same-account agent context, and **`cross_account_consumed_by_agent_count = 0`**.
- **Root Cause:** `TransactionAgent` intentionally filters `prior_suspicious_signals` by `signal.account_id == event.account_id`, and `SupportAgent` does not accept `prior_suspicious_signals`.
- **Conclusion:** Cross-account shared memory retrieval occurs and is audited in `ReplayTraceRecord`, **but Developer 2 standalone agents do not yet reason over cross-account campaign links**. Cross-account reasoning belongs in the integrated Correlation + Authoritative Risk Engine layer (Developer 1 + integrated Memory Explorer / Correlation).

---

## 12. Required Developer 1 APIs and Adapters

To move from standalone Developer 2 vertical to full TrailGuard integration:

1. **Login Agent & Device Agent Adapters** implementing `ExternalEventAgentAdapter` (`analyze(event, *, prior_events, shared_memory_records) -> list[SignalContract]`).
2. **Shared Memory Adapter** conforming to `MemoryAdapter` exposing `SentinelX-Raw-Signals` and `SentinelX-Confirmed-Patterns` namespaces with grounding provenance.
3. **Correlation & Authoritative Risk Engine Pipeline** consuming signals from all 4 agents + cross-account memory patterns and emitting `InvestigationContract` + `AuditContract` records.
4. **Shared Signal & Event Evidence Provider** so `EvidenceService` resolves persisted live `SignalContract` and `EventContract` artifacts rather than falling back to local fixtures or `source_unavailable`.

---

## 13. Required Contract Compatibility Checks

Before enabling cross-team integration, validate automatically:

- All timestamps strictly match `YYYY-MM-DDTHH:MM:SSZ` (UTC `Z`, no offset strings).
- Zero unmodeled fields on strict `additionalProperties: false` contracts (`EventContract`, `SignalContract`, `InvestigationContract`, `AuditContract`, `BenchmarkContract`).
- Exact enum synchronization across Python Pydantic models, TypeScript `contracts.ts`, and root JSON Schemas (`EventType`, `Channel`, `AgentId`, `SignalSeverity`, `RecommendedAction`, `RiskBand`, `InvestigationStatus`, `RelatedEntityType`, `MemoryNamespace`, `BenchmarkMode`, `BenchmarkStatus`).
- Rejection of non-finite numbers (`NaN`, `Infinity`) in `risk_score`, `confidence`, and `score_components`.

---

## 14. Planned Future Integration Test Scenarios

> [!NOTE]
> The scenarios below are **planned cross-team integration tests**. They are **NOT implemented or integrated yet** because Developer 1 Login Agent, Device Agent, Correlation/Risk Engine, and Shared Memory Backend are outside Developer 2 standalone scope.

### Scenario A — Planned Single-Account Multi-Stage ATO
1. Login Agent emits high-risk `login_attempt` signal.
2. Device Agent emits unfamiliar device signal on `device_change`.
3. Support Agent emits `support_social_engineering_indicators` / recovery abuse on `support_ticket` / `password_reset`.
4. Transaction Agent emits `transaction_new_beneficiary` / `transaction_unusual_amount` / `transaction_after_suspicious_activity`.
5. Developer 1 Correlation & Risk Engine computes authoritative risk score, creates `InvestigationContract` (`escalated`), and writes immutable `AuditContract`.
6. Analyst inspects full evidence + timeline in Investigation Workspace and Score Components in Decision Audit UI.

### Scenario B — Planned Cross-Account Distributed Campaign
1. Seed Account A triggers precursor signals and pattern confirmation into `SentinelX-Confirmed-Patterns`.
2. Target Account B exhibits correlated attributes (shared beneficiary / IP / ASN / device cluster).
3. Shared memory adapter surfaces Account A's confirmed pattern to Correlation & Risk Engine (and benchmark adapters).
4. Authoritative risk engine links Account A & Account B campaign entities into Investigation & Decision Audit traces explaining cross-account provenance.

### Scenario C — Planned Full-Agent A/B Evaluation (`no_memory` vs `shared_memory`)
1. Run `POST /api/v1/benchmarks/compare` over canonical `generated` dataset with `require_all_agents=True` (all 4 agents wired).
2. Verify identical dataset SHA-256 and deterministic `replay_output_hashes` per configuration, `partial_coverage=False`, and `136/136` events evaluated.
3. Compare full classification, pre-takeover detection, early detection steps, false-positive rate on benign cross-account controls, and cross-account consumption metrics across JSON/CSV/Markdown exports.

---

## 15. Identified Risks and Unresolved Questions

| Severity | Risk / Open Question | Impact | Mitigation / Owner |
|---|---|---|---|
| **High** | Cross-account memory retrieval is not consumed by standalone Transaction/Support agents (`cross_account_consumed_by_agent_count = 0`). | Standalone A/B benchmark cannot prove cross-account campaign uplift until integrated correlation consumes cross-account signals. | Explicitly documented in reports; owned by Developer 1 Correlation + Risk Engine integration. |
| **High** | Login Agent and Device Agent are unavailable in standalone Developer 2 (`68/136` events unsupported under `partial_coverage`). | Pre-takeover credential probing / device takeover visibility is bounded in standalone mode. | Explicitly surfaced in `AgentCoverageSummary` and Evaluation UI; integrate via `ExternalEventAgentAdapter`. |
| **Medium** | Standalone `EvidenceService` relies on `events.jsonl` and reports `Signal Provider: Unavailable` unless `DEV2_SIGNALS_FIXTURE_PATH` is configured. | Manually seeded investigations or live signals without fixture backing show `Unresolved Ref`. | Wire unified event/signal repository or API client during Phase 10 integration. |
| **Medium** | Production frontend bundle size warning in Vite (`dist/assets/index-*.js` ~810 kB due to Recharts). | Slightly slower cold initial load on slow networks (build succeeds cleanly with 0 errors). | Optional future route-level `React.lazy` code splitting (non-blocking). |
| **Low** | No end-to-end automated Chrome DevTools run completed on this host (`DevToolsActivePort` missing). | Live DOM/visual layout relies on Vitest/Testing Library + live HTTP/CORS checks + user visual inspection. | Enable Chrome `--remote-debugging-port` or follow manual UI checklist before hackathon demo. |
