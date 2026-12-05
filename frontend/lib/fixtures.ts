import type { MemoryFixturesPayload } from "@/lib/api";
import type {
  AgentId,
  AuditRecord,
  BenchmarkRecord,
  EventRecord,
  InvestigationRecord,
  SignalRecord,
} from "@/types/contracts";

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
      "Frozen Signal contract (`agent_id: 'login_agent'`)",
      "Synthetic login_attempt fixture payload support",
    ],
    plannedInPhase2: [
      "Impossible-travel velocity and ASN anomaly detection",
      "Shared memory lookup of historical account baselines",
    ],
    monitoredEventTypes: ["login_attempt", "mfa_challenge", "password_reset"],
    emittedSignalExamples: ["fixture_region_shift_login"],
  },
  {
    agent_id: "device_agent",
    name: "Device Agent",
    domain: "Endpoint Trust & Fingerprint Integrity",
    phase1Status: "Contract & Card Placeholder Only",
    implementedInPhase1: [
      "Frozen Signal contract (`agent_id: 'device_agent'`)",
      "Synthetic device_change fixture payload support",
    ],
    plannedInPhase2: [
      "Unrecognized fingerprint & emulator drift scoring",
      "Cross-account device clustering via shared memory",
    ],
    monitoredEventTypes: ["device_change", "login_attempt"],
    emittedSignalExamples: ["fixture_unregistered_device_enrollment"],
  },
  {
    agent_id: "transaction_agent",
    name: "Transaction Agent",
    domain: "Payment & Beneficiary Risk",
    phase1Status: "Contract & Card Placeholder Only",
    implementedInPhase1: [
      "Frozen Signal contract (`agent_id: 'transaction_agent'`)",
      "Synthetic transaction_initiated fixture payload support",
    ],
    plannedInPhase2: [
      "Post-device-change transfer velocity checks",
      "Real-time payee novelty and threshold evaluation",
    ],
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
      "Synthetic support_ticket fixture payload support",
    ],
    plannedInPhase2: [
      "MFA bypass / SIM-swap ticket intent classification",
      "Cross-channel escalation correlation with login signals",
    ],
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
        source_signal_id: "sig_fixture_002",
        summary:
          "Fixture raw observation: unregistered iOS device enrolled from 203.0.113.17.",
        recorded_at: "2026-12-05T08:14:35Z",
        tags: ["device_change", "unregistered_device", "fixture"],
      },
      {
        memory_id: "mem_raw_fixture_002",
        namespace: "SentinelX-Raw-Signals",
        account_id: "acct_fixture_101",
        source_signal_id: "sig_fixture_003",
        summary:
          "Fixture raw observation: elevated transfer initiated 100s after device change.",
        recorded_at: "2026-12-05T08:16:15Z",
        tags: ["transaction_initiated", "new_payee", "fixture"],
      },
      {
        memory_id: "mem_raw_fixture_003",
        namespace: "SentinelX-Raw-Signals",
        account_id: "acct_fixture_202",
        source_signal_id: "sig_fixture_004",
        summary:
          "Fixture raw observation: support portal MFA bypass inquiry failed verification.",
        recorded_at: "2026-12-05T08:25:10Z",
        tags: ["support_ticket", "mfa_reset", "fixture"],
      },
    ],
    "SentinelX-Confirmed-Patterns": [
      {
        memory_id: "mem_pat_fixture_001",
        namespace: "SentinelX-Confirmed-Patterns",
        pattern_code: "PATTERN_FIXTURE_DEVICE_TO_TRANSFER",
        title: "New Device Enrollment Followed by Elevated Transfer",
        summary:
          "Placeholder confirmed-pattern fixture correlating unregistered device enrollment with short-window outbound transfer.",
        confidence_weight: 0.88,
        updated_at: "2026-12-05T08:17:00Z",
        supporting_signal_ids: ["sig_fixture_002", "sig_fixture_003"],
      },
      {
        memory_id: "mem_pat_fixture_002",
        namespace: "SentinelX-Confirmed-Patterns",
        pattern_code: "PATTERN_FIXTURE_SUPPORT_MFA_SOCIAL",
        title: "Unverified Support Channel MFA Bypass Request",
        summary:
          "Placeholder confirmed-pattern fixture capturing repeated support-channel verification failures.",
        confidence_weight: 0.72,
        updated_at: "2026-12-05T08:26:00Z",
        supporting_signal_ids: ["sig_fixture_004"],
      },
    ],
  },
  source: "frontend_local_fixture",
  meko_connected: false,
  notice:
    "Phase 1 fixture data only. Live shared-memory integration with Meko is deferred to Phase 2.",
};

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
