# SentinelX Shared Data Contracts (Phase 1)

Canonical schemas live in:
- JSON Schema (Draft 2020-12): [`/contracts/`](../contracts/)
- Backend Pydantic v2 models: [`backend/app/schemas/contracts.py`](../backend/app/schemas/contracts.py)
- Frontend TypeScript types: [`frontend/types/contracts.ts`](../frontend/types/contracts.ts)

All timestamps must be ISO-8601 UTC strings ending in `Z` (e.g. `2026-12-05T08:12:00Z`). Naive timestamps or non-UTC offsets are rejected by validation.

---

## Shared Enums

| Enum | Allowed Values |
|---|---|
| `EventType` | `login_attempt`, `device_change`, `password_reset`, `transaction_initiated`, `support_ticket`, `mfa_challenge` |
| `Channel` | `web`, `mobile_ios`, `mobile_android`, `api`, `support_portal` |
| `AgentId` | `login_agent`, `device_agent`, `transaction_agent`, `support_agent` |
| `SignalSeverity` | `low`, `medium`, `high`, `critical` |
| `RecommendedAction` | `allow`, `monitor`, `step_up_mfa`, `temporary_lock`, `escalate_review` |
| `RiskBand` | `low`, `medium`, `high`, `critical` |
| `InvestigationStatus` | `open`, `monitoring`, `escalated`, `resolved`, `dismissed` |
| `BenchmarkMode` | `no_memory`, `shared_memory` |
| `BenchmarkStatus` | `queued`, `running`, `completed`, `failed` |
| `RelatedEntityType` | `account`, `device`, `ip_address`, `session`, `ticket` |
| `MemoryNamespace` | `SentinelX-Raw-Signals`, `SentinelX-Confirmed-Patterns` |

---

## 1. `Event` (`contracts/event.schema.json`)

| Field | Type | Required | Notes |
|---|---|---|---|
| `event_id` | `string` | Yes | Non-empty identifier |
| `account_id` | `string` | Yes | Pseudonymized account identifier |
| `event_type` | `EventType` | Yes | Event category enum |
| `event_timestamp` | `UTCDatetime` | Yes | ISO-8601 UTC timestamp (`Z`) |
| `channel` | `Channel` | Yes | Source channel enum |
| `device_id` | `string \| null` | Optional | Non-blank when provided |
| `ip_address` | `string \| null` | Optional | Valid IPv4 or IPv6 address when provided |
| `attributes` | `object` | Yes | Structured metadata map |

## 2. `Signal` (`contracts/signal.schema.json`)

| Field | Type | Required | Notes |
|---|---|---|---|
| `signal_id` | `string` | Yes | Non-empty identifier |
| `agent_id` | `AgentId` | Yes | Emitting domain agent |
| `account_id` | `string` | Yes | Target account identifier |
| `event_id` | `string` | Yes | Source `event_id` |
| `signal_type` | `string` | Yes | Non-empty indicator identifier |
| `severity` | `SignalSeverity` | Yes | Severity enum |
| `confidence` | `number` | Yes | Float in `[0.0, 1.0]` |
| `observed_at` | `UTCDatetime` | Yes | ISO-8601 UTC timestamp (`Z`) |
| `evidence` | `SignalEvidence[]` | Yes | Array of `{ key, value, description }` |
| `related_entities` | `RelatedEntity[]` | Yes | Array of `{ entity_type, entity_id, relationship }` |
| `recommended_action` | `RecommendedAction` | Yes | Recommended action enum |

## 3. `Investigation` (`contracts/investigation.schema.json`)

| Field | Type | Required | Notes |
|---|---|---|---|
| `investigation_id` | `string` | Yes | Non-empty identifier |
| `account_id` | `string` | Yes | Account under investigation |
| `risk_score` | `number` | Yes | Float in `[0.0, 100.0]` |
| `risk_band` | `RiskBand` | Yes | Risk classification enum |
| `status` | `InvestigationStatus` | Yes | Lifecycle status enum |
| `timeline` | `InvestigationTimelineEntry[]` | Yes | `{ timestamp, actor, event_summary, ref_id? }` |
| `recommendation` | `RecommendedAction` | Yes | Final or current recommended action |

## 4. `Audit` (`contracts/audit.schema.json`)

| Field | Type | Required | Notes |
|---|---|---|---|
| `trace_id` | `string` | Yes | Non-empty trace identifier |
| `event_ids` | `string[]` | Yes | Evaluated event IDs |
| `signal_ids` | `string[]` | Yes | Evaluated signal IDs |
| `memory_refs` | `MemoryReference[]` | Yes | `{ namespace, memory_id, summary }` |
| `score_components` | `Record<string, number>` | Yes | Non-negative score contributions |
| `rule_version` | `string` | Yes | Policy/rule version identifier |
| `recommendation` | `RecommendedAction` | Yes | Decision outcome |
| `created_at` | `UTCDatetime` | Yes | ISO-8601 UTC timestamp (`Z`) |

## 5. `Benchmark` (`contracts/benchmark.schema.json`)

| Field | Type | Required | Notes |
|---|---|---|---|
| `run_id` | `string` | Yes | Non-empty run identifier |
| `mode` | `BenchmarkMode` | Yes | `no_memory` or `shared_memory` |
| `status` | `BenchmarkStatus` | Yes | Execution state enum |
| `metrics` | `Record<string, number \| string \| boolean \| null>` | Yes | Evaluation metrics payload |
| `progress` | `number` | Yes | Percentage in `[0.0, 100.0]` |
| `report_url` | `string \| null` | Optional | Report path or URL when generated |

---

## Phase 2 Developer 1 Intelligence Models

Defined in [`backend/app/schemas/intelligence.py`](../backend/app/schemas/intelligence.py) and [`frontend/types/intelligence.ts`](../frontend/types/intelligence.ts):

- `RawSignalMemoryRecord` (`SentinelX-Raw-Signals`, `status: "provisional"`, rejects sensitive keys like `password`/`api_key`/`token`)
- `ConfirmedPatternMemoryRecord` (`SentinelX-Confirmed-Patterns`, `status: "verified"`, requires `provenance`, `verification_method`, `source_signal_ids`, `source_event_ids`)
- `CorrelationCandidate` (`verification_status: "unverified"`, `correlation_dimensions`, `correlation_reasons`, `matched_pattern_ids`)
- `VerificationDecisionResult` (`outcome: "verified" | "provisional" | "rejected" | "insufficient_evidence"`, `provenance`, optional `confirmed_pattern`)
- `RiskAssessment` (`risk_score` `0..100`, `risk_band`, `reason_codes`, `score_components`, `recommendation`, `rule_version: "sentinelx-risk-v2.0"`)

