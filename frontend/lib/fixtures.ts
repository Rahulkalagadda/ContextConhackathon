import type { MemoryFixturesPayload } from "@/lib/api";
import type {
  AgentId,
  AuditRecord,
  BenchmarkRecord,
  EventRecord,
  InvestigationRecord,
  SignalRecord,
} from "@/types/contracts";
import type {
  AgentStatusSummary,
  ConfirmedPatternMemoryRecord,
  IntelligenceSummaryResponse,
  RawSignalMemoryRecord,
} from "@/types/intelligence";

export interface AgentPlaceholderSpec {
  agent_id: AgentId;
  name: string;
  domain: string;
  phase1Status: "Contract & Card Placeholder Only";
  implementedInPhase1: string[];
  plannedInPhase2: string[];
  monitoredEventTypes: string[];
  emittedSignalExamples: string[];
}

export const AGENT_PLACEHOLDERS: AgentPlaceholderSpec[] = [
  {
    agent_id: "login_agent",
    name: "Login Agent",
    domain: "Authentication & Session Telemetry",
    phase1Status: "Contract & Card Placeholder Only",
    implementedInPhase1: [
      "Deterministic failed-burst, success-after-failures, geo, IP, device, and hour rules",
    ],
    plannedInPhase2: ["Operational in Developer 1 Phase 2"],
    monitoredEventTypes: ["login_attempt", "mfa_challenge", "password_reset"],
    emittedSignalExamples: ["multiple_failed_login_attempts"],
  },
  {
    agent_id: "device_agent",
    name: "Device Agent",
    domain: "Endpoint Trust & Fingerprint Integrity",
    phase1Status: "Contract & Card Placeholder Only",
    implementedInPhase1: [
      "Deterministic first-seen, fingerprint drift, multi-account reuse, rapid switching, pattern match",
    ],
    plannedInPhase2: ["Operational in Developer 1 Phase 2"],
    monitoredEventTypes: ["device_change", "login_attempt"],
    emittedSignalExamples: ["device_multi_account_reuse"],
  },
  {
    agent_id: "transaction_agent",
    name: "Transaction Agent",
    domain: "Payment & Beneficiary Risk",
    phase1Status: "Contract & Card Placeholder Only",
    implementedInPhase1: [
      "Frozen Signal contract (`agent_id: 'transaction_agent'`)",
    ],
    plannedInPhase2: ["Owned independently by Developer 2"],
    monitoredEventTypes: ["transaction_initiated"],
    emittedSignalExamples: ["fixture_post_enrollment_transfer"],
  },
  {
    agent_id: "support_agent",
    name: "Support Agent",
    domain: "Social-Engineering & Recovery Channels",
    phase1Status: "Contract & Card Placeholder Only",
    implementedInPhase1: [
      "Frozen Signal contract (`agent_id: 'support_agent'`)",
    ],
    plannedInPhase2: ["Owned independently by Developer 2"],
    monitoredEventTypes: ["support_ticket", "password_reset"],
    emittedSignalExamples: ["fixture_mfa_reset_inquiry"],
  },
];

export const LOCAL_MEMORY_FIXTURES: MemoryFixturesPayload = {
  categories: {
    "SentinelX-Raw-Signals": [
      {
        memory_id: "mem_raw_fixture_001",
        namespace: "SentinelX-Raw-Signals",
        account_id: "acct_fixture_101",
        source_signal_id: "sig_fixture_001",
        summary:
          "Fixture raw observation: region shift login on 198.51.100.42.",
        recorded_at: "2026-12-05T08:12:05Z",
        tags: ["login_attempt", "fixture"],
      },
    ],
    "SentinelX-Confirmed-Patterns": [
      {
        memory_id: "pat_fixture_001",
        namespace: "SentinelX-Confirmed-Patterns",
        pattern_code: "credential_stuffing_to_new_device_ato",
        title: "Verified Login + Unregistered Device ATO Pattern",
        summary:
          "Verified synthetic pattern correlating login anomaly and unregistered device enrollment.",
        confidence_weight: 0.84,
        updated_at: "2026-12-05T08:15:00Z",
        supporting_signal_ids: ["sig_fixture_001", "sig_fixture_002"],
      },
    ],
  },
  source: "frontend_local_fixture",
  meko_connected: false,
  notice:
    "Showing offline mock memory snapshot because the Developer 1 backend is unavailable.",
};

export const LOCAL_RAW_SIGNAL_RECORDS: RawSignalMemoryRecord[] = [
  {
    memory_id: "mem_raw_fixture_001",
    datapack: "SentinelX-Raw-Signals",
    signal_id: "sig_fixture_001",
    account_id: "acct_fixture_101",
    agent_id: "login_agent",
    signal_type: "fixture_region_shift_login",
    severity: "medium",
    confidence: 0.74,
    evidence: [
      {
        key: "session_origin_delta",
        value: true,
        description:
          "Synthetic fixture indicator showing an atypical login region transition.",
      },
    ],
    related_entities: [
      {
        entity_type: "account",
        entity_id: "acct_fixture_101",
        relationship: "target_account",
      },
      {
        entity_type: "ip_address",
        entity_id: "198.51.100.42",
        relationship: "source_ip",
      },
    ],
    observed_at: "2026-12-05T08:12:05Z",
    source_event_ids: ["evt_fixture_001"],
    status: "provisional",
  },
  {
    memory_id: "mem_raw_fixture_002",
    datapack: "SentinelX-Raw-Signals",
    signal_id: "sig_fixture_002",
    account_id: "acct_fixture_101",
    agent_id: "device_agent",
    signal_type: "fixture_unregistered_device_enrollment",
    severity: "high",
    confidence: 0.86,
    evidence: [
      {
        key: "device_trust_state",
        value: "unregistered",
        description:
          "Synthetic fixture device fingerprint has no prior trusted history.",
      },
    ],
    related_entities: [
      {
        entity_type: "device",
        entity_id: "dev_fixture_ios_99",
        relationship: "newly_observed_device",
      },
    ],
    observed_at: "2026-12-05T08:14:35Z",
    source_event_ids: ["evt_fixture_002"],
    status: "provisional",
  },
];

export const LOCAL_CONFIRMED_PATTERN_RECORDS: ConfirmedPatternMemoryRecord[] = [
  {
    pattern_id: "pat_fixture_001",
    datapack: "SentinelX-Confirmed-Patterns",
    pattern_type: "credential_stuffing_to_new_device_ato",
    description:
      "Verified synthetic pattern: repeated login anomalies followed by unregistered device enrollment.",
    related_identifiers: {
      account_ids: ["acct_fixture_101"],
      device_ids: ["dev_fixture_ios_99"],
      ip_addresses: ["203.0.113.17", "198.51.100.42"],
    },
    source_signal_ids: ["sig_fixture_001", "sig_fixture_002"],
    source_event_ids: ["evt_fixture_001", "evt_fixture_002"],
    verification_result: "verified",
    verification_method: "deterministic_multi_agent_corroboration",
    provenance: {
      correlation_id: "corr_fixture_001",
      verified_by: "sentinelx_verification_service",
      rule_version: "sentinelx-verify-v2.0",
      reason_codes: ["MULTI_AGENT_CORROBORATED", "CROSS_CHANNEL_DEVICE_ANOMALY"],
      evidence_summary: [
        "Login Agent flagged session origin delta (conf=0.74).",
        "Device Agent flagged unregistered device enrollment dev_fixture_ios_99 (conf=0.86).",
      ],
      verified_at: "2026-12-05T08:15:00Z",
    },
    confidence: 0.84,
    created_at: "2026-12-05T08:15:00Z",
    status: "verified",
  },
];

export const LOCAL_FIXTURE_SNAPSHOT: {
  events: EventRecord[];
  signals: SignalRecord[];
  investigations: InvestigationRecord[];
  audits: AuditRecord[];
  benchmarks: BenchmarkRecord[];
} = {
  events: [
    {
      event_id: "evt_fixture_001",
      account_id: "acct_fixture_101",
      event_type: "login_attempt",
      event_timestamp: "2026-12-05T08:12:00Z",
      channel: "web",
      device_id: "dev_fixture_win_01",
      ip_address: "198.51.100.42",
      attributes: {
        is_synthetic_fixture: true,
        outcome: "success",
      },
    },
  ],
  signals: [
    {
      signal_id: "sig_fixture_001",
      agent_id: "login_agent",
      account_id: "acct_fixture_101",
      event_id: "evt_fixture_001",
      signal_type: "fixture_region_shift_login",
      severity: "medium",
      confidence: 0.74,
      observed_at: "2026-12-05T08:12:05Z",
      evidence: [
        {
          key: "session_origin_delta",
          value: true,
          description:
            "Synthetic fixture indicator showing an atypical login region transition.",
        },
      ],
      related_entities: [
        {
          entity_type: "account",
          entity_id: "acct_fixture_101",
          relationship: "target_account",
        },
      ],
      recommended_action: "monitor",
    },
  ],
  investigations: [
    {
      investigation_id: "inv_fixture_001",
      account_id: "acct_fixture_101",
      risk_score: 84.5,
      risk_band: "high",
      status: "escalated",
      timeline: [
        {
          timestamp: "2026-12-05T08:12:05Z",
          actor: "login_agent",
          event_summary: "Fixture signal logged for region shift login.",
          ref_id: "sig_fixture_001",
        },
      ],
      recommendation: "temporary_lock",
    },
  ],
  audits: [
    {
      trace_id: "trace_fixture_001",
      event_ids: ["evt_fixture_001"],
      signal_ids: ["sig_fixture_001"],
      memory_refs: [
        {
          namespace: "SentinelX-Raw-Signals",
          memory_id: "mem_raw_fixture_001",
          summary: "Fixture record of device enrollment prior to transfer activity.",
        },
      ],
      score_components: {
        login_velocity: 22.5,
      },
      rule_version: "phase1-fixture-v1.0",
      recommendation: "temporary_lock",
      created_at: "2026-12-05T08:16:20Z",
    },
  ],
  benchmarks: [
    {
      run_id: "bench_fixture_001",
      mode: "no_memory",
      status: "completed",
      metrics: {
        is_synthetic_fixture: true,
        scenarios_evaluated: 20,
        detection_rate: 0.65,
      },
      progress: 100,
      report_url: "/fixtures/reports/bench_fixture_001.json",
    },
  ],
};

export const LOCAL_AGENT_SUMMARIES: AgentStatusSummary[] = [
  {
    agent_id: "login_agent",
    name: "Login Agent",
    owner: "developer_1",
    operational: true,
    status: "active",
    events_analyzed: 1,
    signals_generated_count: 1,
    latest_signal: LOCAL_FIXTURE_SNAPSHOT.signals[0],
    last_executed_at: "2026-12-05T08:12:05Z",
    configured_rules: [
      "multiple_failed_login_attempts",
      "login_success_after_failures",
      "login_unfamiliar_ip",
      "login_unfamiliar_device",
      "login_geo_inconsistency",
      "login_unusual_hour",
    ],
    notes: "Operational deterministic authentication anomaly agent (Developer 1).",
  },
  {
    agent_id: "device_agent",
    name: "Device Agent",
    owner: "developer_1",
    operational: true,
    status: "active",
    events_analyzed: 1,
    signals_generated_count: 1,
    latest_signal: null,
    last_executed_at: "2026-12-05T08:14:35Z",
    configured_rules: [
      "device_first_seen",
      "device_fingerprint_mismatch",
      "device_multi_account_reuse",
      "device_suspicious_reuse",
      "rapid_device_switching",
      "device_confirmed_pattern_match",
    ],
    notes: "Operational deterministic device integrity & reuse agent (Developer 1).",
  },
  {
    agent_id: "transaction_agent",
    name: "Transaction Agent",
    owner: "developer_2",
    operational: false,
    status: "placeholder_dev2",
    events_analyzed: 0,
    signals_generated_count: 0,
    latest_signal: null,
    last_executed_at: null,
    configured_rules: [],
    notes:
      "Developer 2 integration placeholder. Displays static fixture data only; live transaction scoring belongs to Developer 2.",
  },
  {
    agent_id: "support_agent",
    name: "Support Agent",
    owner: "developer_2",
    operational: false,
    status: "placeholder_dev2",
    events_analyzed: 0,
    signals_generated_count: 0,
    latest_signal: null,
    last_executed_at: null,
    configured_rules: [],
    notes:
      "Developer 2 integration placeholder. Displays static fixture data only; live support-channel analysis belongs to Developer 2.",
  },
];

export const LOCAL_INTELLIGENCE_FALLBACK: IntelligenceSummaryResponse = {
  events_processed: 5,
  generated_signals: 4,
  active_investigations: 2,
  correlated_candidates: 1,
  verified_patterns: 1,
  risk_assessments_count: 1,
  risk_distribution: { low: 0, medium: 0, high: 1, critical: 0 },
  recent_events: LOCAL_FIXTURE_SNAPSHOT.events,
  high_risk_alerts: LOCAL_FIXTURE_SNAPSHOT.signals,
  latest_correlations: [
    {
      correlation_id: "corr_fixture_001",
      account_id: "acct_fixture_101",
      device_ids: ["dev_fixture_ios_99"],
      ip_addresses: ["198.51.100.42"],
      source_signal_ids: ["sig_fixture_001"],
      source_event_ids: ["evt_fixture_001"],
      agent_ids: ["login_agent"],
      correlation_dimensions: ["same_account", "confirmed_pattern_match"],
      correlation_reasons: ["Offline snapshot correlation candidate."],
      matched_pattern_ids: ["pat_fixture_001"],
      correlation_confidence: 0.8,
      window_minutes: 60,
      window_start: "2026-12-05T08:12:00Z",
      window_end: "2026-12-05T08:15:00Z",
      verification_status: "unverified",
    },
  ],
  latest_verifications: [],
  latest_risk_assessments: [],
  agent_statuses: LOCAL_AGENT_SUMMARIES,
  memory_provider: {
    provider: "mock",
    requested_provider: "mock",
    fallback_active: false,
    configured: true,
    status: "ready",
    datapacks: ["SentinelX-Raw-Signals", "SentinelX-Confirmed-Patterns"],
    missing_requirements: [],
    detail: "Offline frontend snapshot (backend offline).",
  },
  simulated_data_notice:
    "Offline local fixture snapshot shown because the FastAPI backend on port 8001 is unreachable.",
  generated_at: "2026-12-05T08:15:00Z",
  metadata: { offline_snapshot: true },
};

/**
 * Synthetic ATO scenario payload executed against live Developer 1 endpoints
 * when the user clicks "Run Synthetic ATO Pipeline".
 */
export const SYNTHETIC_DEMO_ATO_SCENARIO: {
  history_events: EventRecord[];
  events: EventRecord[];
} = {
  history_events: [
    {
      event_id: "evt_demo_base_1",
      account_id: "acct_demo_ato_404",
      event_type: "login_attempt",
      event_timestamp: "2026-12-05T09:00:00Z",
      channel: "web",
      device_id: "dev_demo_trusted_1",
      ip_address: "198.51.100.25",
      attributes: {
        is_synthetic_fixture: true,
        outcome: "success",
        geo_country: "US",
        location_reliable: true,
        device_fingerprint: "fp_trusted_demo_1",
      },
    },
    {
      event_id: "evt_demo_other_acct",
      account_id: "acct_demo_other_777",
      event_type: "login_attempt",
      event_timestamp: "2026-12-05T10:10:00Z",
      channel: "mobile_ios",
      device_id: "dev_demo_shared_rogue",
      ip_address: "203.0.113.88",
      attributes: {
        is_synthetic_fixture: true,
        outcome: "failure",
        device_fingerprint: "fp_rogue_demo_88",
      },
    },
  ],
  events: [
    {
      event_id: "evt_demo_fail_1",
      account_id: "acct_demo_ato_404",
      event_type: "login_attempt",
      event_timestamp: "2026-12-05T10:20:00Z",
      channel: "web",
      device_id: "dev_demo_shared_rogue",
      ip_address: "203.0.113.88",
      attributes: {
        is_synthetic_fixture: true,
        outcome: "failure",
        geo_country: "US",
        location_reliable: true,
        device_fingerprint: "fp_rogue_demo_88",
      },
    },
    {
      event_id: "evt_demo_fail_2",
      account_id: "acct_demo_ato_404",
      event_type: "login_attempt",
      event_timestamp: "2026-12-05T10:22:00Z",
      channel: "web",
      device_id: "dev_demo_shared_rogue",
      ip_address: "203.0.113.88",
      attributes: {
        is_synthetic_fixture: true,
        outcome: "failure",
        geo_country: "US",
        location_reliable: true,
        device_fingerprint: "fp_rogue_demo_88",
      },
    },
    {
      event_id: "evt_demo_fail_3",
      account_id: "acct_demo_ato_404",
      event_type: "login_attempt",
      event_timestamp: "2026-12-05T10:24:00Z",
      channel: "web",
      device_id: "dev_demo_shared_rogue",
      ip_address: "203.0.113.88",
      attributes: {
        is_synthetic_fixture: true,
        outcome: "failure",
        geo_country: "US",
        location_reliable: true,
        device_fingerprint: "fp_rogue_demo_88",
      },
    },
    {
      event_id: "evt_demo_success_4",
      account_id: "acct_demo_ato_404",
      event_type: "login_attempt",
      event_timestamp: "2026-12-05T10:25:00Z",
      channel: "web",
      device_id: "dev_demo_shared_rogue",
      ip_address: "203.0.113.88",
      attributes: {
        is_synthetic_fixture: true,
        outcome: "success",
        geo_country: "DE",
        location_reliable: true,
        device_fingerprint: "fp_rogue_demo_88",
      },
    },
  ],
};
