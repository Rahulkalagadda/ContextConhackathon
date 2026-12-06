import type {
  AgentId,
  AuditRecord,
  BenchmarkMode,
  BenchmarkRecord,
  BenchmarkStatus,
  EventRecord,
  InvestigationRecord,
  RelatedEntityType,
  SignalRecord,
  SignalSeverity,
  UTCTimestamp,
} from "./contracts";

export interface ApiListResponse<T> {
  items: T[];
  total: number;
  source: string;
  api_version: string;
}

export interface ApiErrorEnvelope {
  detail: string;
  error_code: string;
  request_id?: string | null;
  timestamp: UTCTimestamp;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  workstream: "developer2";
  version: string;
  environment: string;
  port: number;
  database: {
    status: "connected" | "error";
    driver: string;
    database_path: string;
  };
  contracts_loaded: string[];
  timestamp: UTCTimestamp;
}

export interface EvidenceBundle {
  events: EventRecord[];
  signals: SignalRecord[];
}

export interface LinkedEntityWithProvenance {
  entity_type: RelatedEntityType;
  entity_id: string;
  relationship: string;
  provenance_ref_ids: string[];
}

export interface EvidenceAvailability {
  events_available: boolean;
  signals_available: boolean;
  resolution_status: "resolved" | "partial" | "not_found" | "source_unavailable";
  detail: string;
}

export interface InvestigationDetailResponse {
  investigation: InvestigationRecord;
  evidence: EvidenceBundle;
  linked_entities: LinkedEntityWithProvenance[];
  unresolved_refs: string[];
  evidence_source: string;
  evidence_availability: EvidenceAvailability;
  api_version: string;
}

export interface AuditDetailResponse {
  audit: AuditRecord;
  evidence: EvidenceBundle;
  unresolved_event_ids: string[];
  unresolved_signal_ids: string[];
  evidence_source: string;
  evidence_availability: EvidenceAvailability;
  api_version: string;
}

export interface DatasetCatalogEntry {
  dataset_id: string;
  manifest_id?: string | null;
  event_count: number;
  events_sha256: string;
}

export interface EvaluationDatasetListResponse {
  datasets: DatasetCatalogEntry[];
  allowlist: string[];
  api_version: string;
}

export interface AgentCoverageSummary {
  partial_coverage: boolean;
  available_agents: string[];
  unavailable_agents: string[];
  supported_event_types: string[];
  unsupported_event_types: string[];
}

export interface RetrievalTraceMetadata {
  enabled: boolean;
  status:
    | "disabled"
    | "retrieved_with_records"
    | "retrieved_empty"
    | "unavailable"
    | "error";
  retrieved_count: number;
  retrieved_memory_ids: string[];
  retrieved_namespaces: string[];
  query_evidence_keys: string[];
  duration_ms: number;
  adapter_version: string;
}

export interface ContextProvenance {
  prior_same_account_events: number;
  prior_transactions: number;
  prior_support_events: number;
  prior_mfa_events: number;
  common_context_digest: string;
  shared_memory_enabled: boolean;
  memory_records_retrieved: number;
  memory_records_mapped_to_agent: number;
  cross_account_memory_count: number;
}

export interface ReplayTraceRecord {
  run_id: string;
  sequence_index: number;
  event_id: string;
  event_timestamp: UTCTimestamp;
  account_id: string;
  agent_id?: AgentId | null;
  execution_status: "executed" | "unsupported_agent_missing" | "agent_error";
  signals: SignalRecord[];
  retrieval: RetrievalTraceMetadata;
  context_provenance: ContextProvenance;
  error_message?: string | null;
}

export interface BenchmarkResultsResponse {
  run_id: string;
  mode: BenchmarkMode;
  status: BenchmarkStatus;
  dataset_metadata: Record<string, string | number | null>;
  agent_coverage: AgentCoverageSummary;
  replay_output_hash?: string | null;
  items: ReplayTraceRecord[];
  total: number;
  source: string;
  api_version: string;
}

export interface BenchmarkCompareResponse {
  experiment_id: string;
  dataset_metadata: Record<string, string | number | null>;
  run_no_memory: BenchmarkRecord;
  run_shared_memory: BenchmarkRecord;
  agent_coverage: AgentCoverageSummary;
  execution_summaries: {
    no_memory: Record<string, number | string | boolean>;
    shared_memory: Record<string, number | string | boolean>;
  };
  replay_output_hashes: {
    no_memory?: string | null;
    shared_memory?: string | null;
  };
  experimental_invariants: Record<string, boolean | string>;
  execution_model: string;
  api_version: string;
}

export interface ConfusionMatrix {
  tp: number;
  fp: number;
  tn: number;
  fn: number;
  evaluated_targets: number;
  excluded_targets: number;
  exclusion_reasons: Record<string, number>;
  supported_events: number;
  unsupported_events: number;
}

export interface ClassificationMetrics {
  precision: number | null;
  recall: number | null;
  false_positive_rate: number | null;
  confusion_matrix: ConfusionMatrix;
}

export interface ScenarioTimingMetrics {
  total_attack_scenarios: number;
  evaluable_attack_scenarios: number;
  unevaluable_attack_scenarios: number;
  detected_attack_scenarios: number;
  attack_detection_rate: number | null;
  takeover_evaluable_scenarios: number;
  unevaluable_takeover_scenarios: number;
  pre_takeover_detected_scenarios: number;
  pre_takeover_detection_rate: number | null;
  early_detection_steps_mean: number | null;
  early_detection_steps_median: number | null;
  early_detection_samples: number;
  detection_latency_seconds_mean: number | null;
  detection_latency_seconds_median: number | null;
  earliest_detection_seconds: number | null;
  latest_detection_seconds: number | null;
  processing_latency_status: string;
}

export interface MemoryEvaluationMetrics {
  total_retrieval_queries: number;
  successful_queries: number;
  queries_with_records: number;
  retrieval_success_rate: number | null;
  query_execution_success_rate: number | null;
  average_records_retrieved: number | null;
  cross_account_retrieval_count: number;
  retrievals_with_usable_context: number;
  cross_account_consumed_by_agent_count: number;
}

export interface EvaluationCoverageReport {
  partial_coverage: boolean;
  coverage_status: "partial_coverage" | "full_coverage";
  available_agents: string[];
  unavailable_agents: string[];
  supported_event_count: number;
  unsupported_event_count: number;
  unevaluable_scenarios: Array<Record<string, string>>;
}

export interface SingleRunEvaluation {
  run_id: string;
  mode: BenchmarkMode;
  classification: ClassificationMetrics;
  scenario_metrics: ScenarioTimingMetrics;
  memory_metrics: MemoryEvaluationMetrics;
  coverage: EvaluationCoverageReport;
  monitoring_only_signal_count: number;
  actionable_signal_count: number;
}

export interface MetricDelta {
  metric_name: string;
  no_memory_value: number | null;
  shared_memory_value: number | null;
  absolute_difference: number | null;
  relative_percent_difference: number | null;
  status: "improved" | "unchanged" | "regressed" | "not_comparable";
  higher_is_better: boolean | null;
}

export interface EvaluationReportPayload {
  report_id: string;
  experiment_id: string;
  dataset_id: string;
  dataset_sha256: string;
  generated_at: UTCTimestamp;
  evaluation_version: string;
  evaluation_methodology: Record<string, unknown>;
  coverage_status: string;
  ground_truth_integrity_status: string;
  no_memory_evaluation: SingleRunEvaluation;
  shared_memory_evaluation: SingleRunEvaluation;
  comparison_results: MetricDelta[];
  known_limitations: string[];
}

export interface EvaluateExperimentRequest {
  min_alert_severity?: SignalSeverity;
  force_regenerate?: boolean;
}
