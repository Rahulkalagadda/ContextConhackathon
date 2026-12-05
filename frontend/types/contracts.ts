/**
 * Frozen SentinelX Phase 1 shared data contracts (TypeScript).
 *
 * Mirrors `/contracts/*.schema.json` and `backend/app/schemas/contracts.py`.
 * All timestamps are ISO-8601 UTC strings ending with `Z` (e.g. `2026-12-05T08:15:00Z`).
 */

export type UTCTimestamp = string;

export type EventType =
  | "login_attempt"
  | "device_change"
  | "password_reset"
  | "transaction_initiated"
  | "support_ticket"
  | "mfa_challenge";

export type Channel =
  | "web"
  | "mobile_ios"
  | "mobile_android"
  | "api"
  | "support_portal";

export type AgentId =
  | "login_agent"
  | "device_agent"
  | "transaction_agent"
  | "support_agent";

export type SignalSeverity = "low" | "medium" | "high" | "critical";

export type RecommendedAction =
  | "allow"
  | "monitor"
  | "step_up_mfa"
  | "temporary_lock"
  | "escalate_review";

export type RiskBand = "low" | "medium" | "high" | "critical";

export type InvestigationStatus =
  | "open"
  | "monitoring"
  | "escalated"
  | "resolved"
  | "dismissed";

export type BenchmarkMode = "no_memory" | "shared_memory";

export type BenchmarkStatus = "queued" | "running" | "completed" | "failed";

export type RelatedEntityType =
  | "account"
  | "device"
  | "ip_address"
  | "session"
  | "ticket";

export type MemoryNamespace =
  | "SentinelX-Raw-Signals"
  | "SentinelX-Confirmed-Patterns";

export interface EventRecord {
  event_id: string;
  account_id: string;
  event_type: EventType;
  event_timestamp: UTCTimestamp;
  channel: Channel;
  device_id?: string | null;
  ip_address?: string | null;
  attributes: Record<string, unknown>;
}

export interface SignalEvidence {
  key: string;
  value: string | number | boolean;
  description: string;
}

export interface RelatedEntity {
  entity_type: RelatedEntityType;
  entity_id: string;
  relationship: string;
}

export interface SignalRecord {
  signal_id: string;
  agent_id: AgentId;
  account_id: string;
  event_id: string;
  signal_type: string;
  severity: SignalSeverity;
  confidence: number;
  observed_at: UTCTimestamp;
  evidence: SignalEvidence[];
  related_entities: RelatedEntity[];
  recommended_action: RecommendedAction;
}

export interface InvestigationTimelineEntry {
  timestamp: UTCTimestamp;
  actor: string;
  event_summary: string;
  ref_id?: string | null;
}

export interface InvestigationRecord {
  investigation_id: string;
  account_id: string;
  risk_score: number;
  risk_band: RiskBand;
  status: InvestigationStatus;
  timeline: InvestigationTimelineEntry[];
  recommendation: RecommendedAction;
}

export interface MemoryReference {
  namespace: MemoryNamespace;
  memory_id: string;
  summary: string;
}

export interface AuditRecord {
  trace_id: string;
  event_ids: string[];
  signal_ids: string[];
  memory_refs: MemoryReference[];
  score_components: Record<string, number>;
  rule_version: string;
  recommendation: RecommendedAction;
  created_at: UTCTimestamp;
}

export type BenchmarkMetrics = Record<
  string,
  number | string | boolean | null
>;

export interface BenchmarkRecord {
  run_id: string;
  mode: BenchmarkMode;
  status: BenchmarkStatus;
  metrics: BenchmarkMetrics;
  progress: number;
  report_url?: string | null;
}

export interface ApiListResponse<T> {
  items: T[];
  total: number;
  source: string;
  api_version: string;
}

export interface MemoryProviderHealthSummary {
  provider: "mock" | "meko";
  requested_provider: "mock" | "meko";
  fallback_active: boolean;
  configured: boolean;
  status: "ready" | "fallback_mock" | "not_configured" | "error";
  datapacks: string[];
  missing_requirements: string[];
  detail: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  environment: string;
  database: {
    status: "connected" | "error";
    driver: string;
  };
  meko_integration: {
    enabled: boolean;
    required: boolean;
    status: "disabled_phase1" | "configured";
  };
  memory_provider?: MemoryProviderHealthSummary | null;
  timestamp: UTCTimestamp;
}
