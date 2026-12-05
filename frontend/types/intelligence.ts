/**
 * Phase 2 Developer 1 intelligence, collective memory, correlation, verification, and risk types.
 * Mirrors `backend/app/schemas/intelligence.py`.
 */

import type {
  AgentId,
  EventRecord,
  MemoryProviderHealthSummary,
  RecommendedAction,
  RelatedEntity,
  RiskBand,
  SignalEvidence,
  SignalRecord,
  SignalSeverity,
  UTCTimestamp,
} from "@/types/contracts";

export interface RawSignalMemoryRecord {
  memory_id: string;
  datapack: "SentinelX-Raw-Signals";
  signal_id: string;
  account_id: string;
  agent_id: AgentId;
  signal_type: string;
  severity: SignalSeverity;
  confidence: number;
  evidence: SignalEvidence[];
  related_entities: RelatedEntity[];
  observed_at: UTCTimestamp;
  source_event_ids: string[];
  status: "provisional";
}

export interface RelatedPatternIdentifiers {
  account_ids: string[];
  device_ids: string[];
  ip_addresses: string[];
}

export interface PatternProvenance {
  correlation_id?: string | null;
  verified_by: string;
  rule_version: string;
  reason_codes: string[];
  evidence_summary: string[];
  verified_at: UTCTimestamp;
}

export interface ConfirmedPatternMemoryRecord {
  pattern_id: string;
  datapack: "SentinelX-Confirmed-Patterns";
  pattern_type: string;
  description: string;
  related_identifiers: RelatedPatternIdentifiers;
  source_signal_ids: string[];
  source_event_ids: string[];
  verification_result: "verified";
  verification_method: string;
  provenance: PatternProvenance;
  confidence: number;
  created_at: UTCTimestamp;
  status: "verified";
}

export type CorrelationDimension =
  | "same_account"
  | "same_device"
  | "same_ip"
  | "shared_related_entity"
  | "confirmed_pattern_match";

export type VerificationOutcome =
  | "verified"
  | "provisional"
  | "rejected"
  | "insufficient_evidence";

export interface CorrelationCandidate {
  correlation_id: string;
  account_id?: string | null;
  device_ids: string[];
  ip_addresses: string[];
  source_signal_ids: string[];
  source_event_ids: string[];
  agent_ids: AgentId[];
  correlation_dimensions: CorrelationDimension[];
  correlation_reasons: string[];
  matched_pattern_ids: string[];
  correlation_confidence: number;
  window_minutes: number;
  window_start: UTCTimestamp;
  window_end: UTCTimestamp;
  verification_status: "unverified";
}

export interface CorrelationResult {
  candidates: CorrelationCandidate[];
  uncorrelated_signal_ids: string[];
  total_signals_evaluated: number;
  window_minutes: number;
}

export interface CorrelationAnalyzeResponse {
  result: CorrelationResult;
  persisted_candidates: number;
}

export interface VerificationProvenance {
  source_signal_ids: string[];
  source_event_ids: string[];
  matched_pattern_ids: string[];
  verification_method: string;
  rule_version: string;
  evaluated_at: UTCTimestamp;
}

export interface VerificationDecisionResult {
  decision_id: string;
  correlation_id: string;
  outcome: VerificationOutcome;
  reason_codes: string[];
  explanation: string;
  provenance: VerificationProvenance;
  confirmed_pattern?: ConfirmedPatternMemoryRecord | null;
  created_new_pattern: boolean;
}

export interface RiskAssessment {
  assessment_id: string;
  account_id?: string | null;
  correlation_id?: string | null;
  risk_score: number;
  risk_band: RiskBand;
  reason_codes: string[];
  score_components: Record<string, number>;
  recommendation: RecommendedAction;
  rule_version: string;
  evaluated_signal_ids: string[];
  matched_pattern_ids: string[];
  assessed_at: UTCTimestamp;
}

export interface AgentStatusSummary {
  agent_id: AgentId;
  name: string;
  owner: "developer_1" | "developer_2";
  operational: boolean;
  status: "active" | "placeholder_dev2";
  events_analyzed: number;
  signals_generated_count: number;
  latest_signal?: SignalRecord | null;
  last_executed_at?: UTCTimestamp | null;
  configured_rules: string[];
  notes: string;
}

export interface AgentListResponse {
  agents: AgentStatusSummary[];
  api_version: string;
}

export interface AgentAnalyzeRequest {
  events: EventRecord[];
  history_events?: EventRecord[];
  persist?: boolean;
  write_to_raw_memory?: boolean;
}

export interface AgentAnalyzeResponse {
  agent_id: AgentId;
  events_analyzed: number;
  signals_generated: SignalRecord[];
  raw_memory_records_written: number;
  executed_at: UTCTimestamp;
}

export interface RawSignalListResponse {
  items: RawSignalMemoryRecord[];
  total: number;
  datapack: "SentinelX-Raw-Signals";
  provider: "mock" | "meko";
}

export interface ConfirmedPatternListResponse {
  items: ConfirmedPatternMemoryRecord[];
  total: number;
  datapack: "SentinelX-Confirmed-Patterns";
  provider: "mock" | "meko";
}

export interface IntelligenceSummaryResponse {
  events_processed: number;
  generated_signals: number;
  active_investigations: number;
  correlated_candidates: number;
  verified_patterns: number;
  risk_assessments_count: number;
  risk_distribution: Record<string, number>;
  recent_events: EventRecord[];
  high_risk_alerts: SignalRecord[];
  latest_correlations: CorrelationCandidate[];
  latest_verifications: VerificationDecisionResult[];
  latest_risk_assessments: RiskAssessment[];
  agent_statuses: AgentStatusSummary[];
  memory_provider: MemoryProviderHealthSummary;
  simulated_data_notice: string;
  generated_at: UTCTimestamp;
  metadata: Record<string, unknown>;
}
