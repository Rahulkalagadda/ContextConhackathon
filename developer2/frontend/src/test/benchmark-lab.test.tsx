import { QueryClient } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppProviders } from "@/app/providers";
import { AppRoutes } from "@/app/router";

function renderRoute(initialEntry: string) {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: 0 },
      mutations: { retry: false },
    },
  });
  return render(
    <AppProviders client={client}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <AppRoutes />
      </MemoryRouter>
    </AppProviders>,
  );
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const SAMPLE_EVAL_REPORT = {
  report_id: "eval-rep-1",
  experiment_id: "exp-1",
  dataset_id: "generated",
  dataset_sha256: "abc123def456",
  generated_at: "2026-01-02T00:00:00Z",
  evaluation_version: "1.0.0",
  evaluation_methodology: { unit: "scenario_and_event" },
  coverage_status: "partial_coverage",
  ground_truth_integrity_status: "isolated",
  no_memory_evaluation: {
    run_id: "run-no-mem",
    mode: "no_memory",
    classification: {
      precision: 0.75,
      recall: 0.5,
      false_positive_rate: 0.1,
      confusion_matrix: {
        tp: 3,
        fp: 1,
        tn: 9,
        fn: 3,
        evaluated_targets: 16,
        excluded_targets: 4,
        exclusion_reasons: { unsupported_agent_missing: 4 },
        supported_events: 16,
        unsupported_events: 4,
      },
    },
    scenario_metrics: {
      total_attack_scenarios: 5,
      evaluable_attack_scenarios: 4,
      unevaluable_attack_scenarios: 1,
      detected_attack_scenarios: 2,
      attack_detection_rate: 0.5,
      takeover_evaluable_scenarios: 4,
      unevaluable_takeover_scenarios: 1,
      pre_takeover_detected_scenarios: 1,
      pre_takeover_detection_rate: 0.25,
      early_detection_steps_mean: null,
      early_detection_steps_median: null,
      early_detection_samples: 0,
      detection_latency_seconds_mean: 120,
      detection_latency_seconds_median: 120,
      earliest_detection_seconds: 120,
      latest_detection_seconds: 120,
      processing_latency_status: "not_measured",
    },
    memory_metrics: {
      total_retrieval_queries: 16,
      successful_queries: 0,
      queries_with_records: 0,
      retrieval_success_rate: null,
      query_execution_success_rate: 0,
      average_records_retrieved: 0,
      cross_account_retrieval_count: 0,
      retrievals_with_usable_context: 0,
      cross_account_consumed_by_agent_count: 0,
    },
    coverage: {
      partial_coverage: true,
      coverage_status: "partial_coverage",
      available_agents: ["transaction_agent", "support_agent"],
      unavailable_agents: ["login_agent", "device_agent"],
      supported_event_count: 16,
      unsupported_event_count: 4,
      unevaluable_scenarios: [
        { scenario_id: "scen-mfa", reason: "requires_login_agent" },
      ],
    },
    monitoring_only_signal_count: 1,
    actionable_signal_count: 4,
  },
  shared_memory_evaluation: {
    run_id: "run-shared-mem",
    mode: "shared_memory",
    classification: {
      precision: 0.85,
      recall: 0.75,
      false_positive_rate: 0.05,
      confusion_matrix: {
        tp: 5,
        fp: 1,
        tn: 9,
        fn: 1,
        evaluated_targets: 16,
        excluded_targets: 4,
        exclusion_reasons: { unsupported_agent_missing: 4 },
        supported_events: 16,
        unsupported_events: 4,
      },
    },
    scenario_metrics: {
      total_attack_scenarios: 5,
      evaluable_attack_scenarios: 4,
      unevaluable_attack_scenarios: 1,
      detected_attack_scenarios: 4,
      attack_detection_rate: 1.0,
      takeover_evaluable_scenarios: 4,
      unevaluable_takeover_scenarios: 1,
      pre_takeover_detected_scenarios: 3,
      pre_takeover_detection_rate: 0.75,
      early_detection_steps_mean: 2.0,
      early_detection_steps_median: 2.0,
      early_detection_samples: 3,
      detection_latency_seconds_mean: 45,
      detection_latency_seconds_median: 40,
      earliest_detection_seconds: 15,
      latest_detection_seconds: 90,
      processing_latency_status: "not_measured",
    },
    memory_metrics: {
      total_retrieval_queries: 16,
      successful_queries: 16,
      queries_with_records: 10,
      retrieval_success_rate: 0.625,
      query_execution_success_rate: 1.0,
      average_records_retrieved: 2.1,
      cross_account_retrieval_count: 4,
      retrievals_with_usable_context: 6,
      cross_account_consumed_by_agent_count: 2,
    },
    coverage: {
      partial_coverage: true,
      coverage_status: "partial_coverage",
      available_agents: ["transaction_agent", "support_agent"],
      unavailable_agents: ["login_agent", "device_agent"],
      supported_event_count: 16,
      unsupported_event_count: 4,
      unevaluable_scenarios: [
        { scenario_id: "scen-mfa", reason: "requires_login_agent" },
      ],
    },
    monitoring_only_signal_count: 1,
    actionable_signal_count: 6,
  },
  comparison_results: [
    {
      metric_name: "precision",
      no_memory_value: 0.75,
      shared_memory_value: 0.85,
      absolute_difference: 0.1,
      relative_percent_difference: 13.3,
      status: "improved",
      higher_is_better: true,
    },
    {
      metric_name: "retrieval_success_rate",
      no_memory_value: null,
      shared_memory_value: 0.625,
      absolute_difference: null,
      relative_percent_difference: null,
      status: "not_comparable",
      higher_is_better: true,
    },
  ],
  known_limitations: [
    "Login Agent and Device Agent remain unimplemented in Developer 2 standalone mode.",
  ],
};

describe("Benchmark Lab", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("loads canonical /evaluation-datasets and submits a paired A/B comparison", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return jsonResponse({
          status: "ok",
          service: "trailguard-dev2",
          workstream: "developer2",
          version: "0.1.0",
          environment: "test",
          port: 8002,
          database: { status: "connected", driver: "sqlite", database_path: ":memory:" },
          contracts_loaded: [],
          timestamp: "2026-01-01T00:00:00Z",
        });
      }
      if (url.includes("/api/v1/benchmarks/evaluation-datasets")) {
        return jsonResponse({
          datasets: [
            {
              dataset_id: "generated",
              manifest_id: "manifest-v1",
              event_count: 42,
              events_sha256: "sha256-gen",
            },
          ],
          allowlist: ["generated"],
          api_version: "v1",
        });
      }
      if (url.includes("/api/v1/benchmarks/evaluations")) {
        return jsonResponse({
          items: [],
          total: 0,
          source: "sqlite",
          api_version: "v1",
        });
      }
      if (url.endsWith("/api/v1/benchmarks/compare") && init?.method === "POST") {
        return jsonResponse(
          {
            experiment_id: "exp-1",
            dataset_metadata: { dataset_id: "generated" },
            run_no_memory: {
              run_id: "run-no-mem",
              mode: "no_memory",
              status: "completed",
              metrics: {},
              progress: 1,
            },
            run_shared_memory: {
              run_id: "run-shared-mem",
              mode: "shared_memory",
              status: "completed",
              metrics: {},
              progress: 1,
            },
            agent_coverage: {
              partial_coverage: true,
              available_agents: ["transaction_agent", "support_agent"],
              unavailable_agents: ["login_agent", "device_agent"],
              supported_event_types: ["transaction_initiated", "support_ticket"],
              unsupported_event_types: ["login_attempt", "device_change"],
            },
            execution_summaries: { no_memory: {}, shared_memory: {} },
            replay_output_hashes: { no_memory: "h1", shared_memory: "h2" },
            experimental_invariants: { same_dataset: true },
            execution_model: "deterministic_ab",
            api_version: "v1",
          },
          201,
        );
      }
      if (url.includes("/api/v1/benchmarks/experiments/exp-1/evaluation")) {
        return jsonResponse(
          { detail: "Not evaluated", error_code: "EVALUATION_NOT_FOUND" },
          404,
        );
      }
      if (url.includes("/api/v1/benchmarks/experiments/exp-1")) {
        return jsonResponse({
          experiment_id: "exp-1",
          dataset_metadata: { dataset_id: "generated" },
          run_no_memory: {
            run_id: "run-no-mem",
            mode: "no_memory",
            status: "completed",
            metrics: {},
            progress: 1,
          },
          run_shared_memory: {
            run_id: "run-shared-mem",
            mode: "shared_memory",
            status: "completed",
            metrics: {},
            progress: 1,
          },
          agent_coverage: {
            partial_coverage: true,
            available_agents: ["transaction_agent", "support_agent"],
            unavailable_agents: ["login_agent", "device_agent"],
            supported_event_types: ["transaction_initiated", "support_ticket"],
            unsupported_event_types: ["login_attempt", "device_change"],
          },
          execution_summaries: { no_memory: {}, shared_memory: {} },
          replay_output_hashes: { no_memory: "h1", shared_memory: "h2" },
          experimental_invariants: { same_dataset: true },
          execution_model: "deterministic_ab",
          api_version: "v1",
        });
      }
      if (url.includes("/api/v1/benchmarks/runs")) {
        return jsonResponse({
          items: [],
          total: 0,
          source: "sqlite",
          api_version: "v1",
        });
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/benchmarks");

    await waitFor(() => {
      expect(
        screen.getByRole("option", { name: /generated \(42 events\)/i }),
      ).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Run Paired A\/B Comparison/i }),
    );

    await waitFor(() => {
      expect(
        screen.getByText(/has not been evaluated yet/i),
      ).toBeInTheDocument();
    });
    expect(screen.getAllByText("exp-1").length).toBeGreaterThanOrEqual(1);
  });

  it("renders evaluation dashboard with strict null -> N/A handling and known limitations", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return jsonResponse({
          status: "ok",
          service: "trailguard-dev2",
          workstream: "developer2",
          version: "0.1.0",
          environment: "test",
          port: 8002,
          database: { status: "connected", driver: "sqlite", database_path: ":memory:" },
          contracts_loaded: [],
          timestamp: "2026-01-01T00:00:00Z",
        });
      }
      if (url.endsWith("/api/v1/benchmarks/evaluations/eval-rep-1")) {
        return jsonResponse(SAMPLE_EVAL_REPORT);
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/benchmarks/evaluations/eval-rep-1");

    await waitFor(() => {
      expect(
        screen.getByText(/Full Metric Delta Table/i),
      ).toBeInTheDocument();
    });

    expect(screen.getByText("improved")).toBeInTheDocument();
    expect(screen.getByText("not comparable")).toBeInTheDocument();
    expect(screen.getAllByText("N/A").length).toBeGreaterThanOrEqual(2);
    expect(
      screen.getByText(
        /Login Agent and Device Agent remain unimplemented in Developer 2 standalone mode/i,
      ),
    ).toBeInTheDocument();
  });

  it("evaluates an experiment, triggers JSON/CSV/Markdown exports, and expands benchmark run traces", async () => {
    const createObjectURL = vi.fn(() => "blob:mock-url");
    const revokeObjectURL = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      value: createObjectURL,
      configurable: true,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      value: revokeObjectURL,
      configurable: true,
    });

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return jsonResponse({
          status: "ok",
          service: "trailguard-dev2",
          workstream: "developer2",
          version: "0.1.0",
          environment: "test",
          port: 8002,
          database: { status: "connected", driver: "sqlite", database_path: ":memory:" },
          contracts_loaded: [],
          timestamp: "2026-01-01T00:00:00Z",
        });
      }
      if (url.endsWith("/api/v1/benchmarks/experiments/exp-1/evaluation")) {
        return jsonResponse({ detail: "Not found", error_code: "not_found" }, 404);
      }
      if (
        url.endsWith("/api/v1/benchmarks/experiments/exp-1/evaluate") &&
        init?.method === "POST"
      ) {
        return jsonResponse(SAMPLE_EVAL_REPORT, 201);
      }
      if (url.endsWith("/api/v1/benchmarks/experiments/exp-1")) {
        return jsonResponse({
          experiment_id: "exp-1",
          dataset_metadata: { dataset_id: "generated" },
          run_no_memory: {
            run_id: "run-no-mem",
            mode: "no_memory",
            status: "completed",
            metrics: {},
            progress: 1,
          },
          run_shared_memory: {
            run_id: "run-shared-mem",
            mode: "shared_memory",
            status: "completed",
            metrics: {},
            progress: 1,
          },
          agent_coverage: {
            partial_coverage: true,
            available_agents: ["transaction_agent", "support_agent"],
            unavailable_agents: ["login_agent", "device_agent"],
            supported_event_types: ["transaction_initiated"],
            unsupported_event_types: ["login_attempt"],
          },
          execution_summaries: { no_memory: {}, shared_memory: {} },
          replay_output_hashes: { no_memory: "h1", shared_memory: "h2" },
          experimental_invariants: { same_dataset: true },
          execution_model: "deterministic_ab",
          api_version: "v1",
        });
      }
      if (url.endsWith("/api/v1/benchmarks/evaluations/eval-rep-1")) {
        return jsonResponse(SAMPLE_EVAL_REPORT);
      }
      if (url.includes("/api/v1/benchmarks/evaluations/eval-rep-1/export")) {
        return new Response("exported-content", {
          status: 200,
          headers: {
            "Content-Type": "text/plain",
            "Content-Disposition": 'attachment; filename="eval-rep-1.txt"',
          },
        });
      }
      if (url.includes("/api/v1/benchmarks/runs/run-shared-mem/results")) {
        return jsonResponse({
          run_id: "run-shared-mem",
          mode: "shared_memory",
          status: "completed",
          dataset_metadata: { dataset_id: "generated" },
          agent_coverage: {
            partial_coverage: true,
            available_agents: ["transaction_agent", "support_agent"],
            unavailable_agents: ["login_agent", "device_agent"],
            supported_event_types: ["transaction_initiated"],
            unsupported_event_types: ["login_attempt"],
          },
          replay_output_hash: "hash-shared-1",
          items: [
            {
              run_id: "run-shared-mem",
              sequence_index: 0,
              event_id: "evt-trace-0",
              event_timestamp: "2026-01-01T10:00:00Z",
              account_id: "acct-0",
              agent_id: "transaction_agent",
              execution_status: "executed",
              signals: [],
              retrieval: {
                enabled: true,
                status: "retrieved_with_records",
                retrieved_count: 2,
                retrieved_memory_ids: ["mem-1", "mem-2"],
                retrieved_namespaces: ["SentinelX-Raw-Signals"],
                query_evidence_keys: ["beneficiary_id"],
                duration_ms: 1.2,
                adapter_version: "in_memory_v1",
              },
              context_provenance: {
                prior_same_account_events: 1,
                prior_transactions: 1,
                prior_support_events: 0,
                prior_mfa_events: 0,
                common_context_digest: "digest-0",
                shared_memory_enabled: true,
                memory_records_retrieved: 2,
                memory_records_mapped_to_agent: 1,
                cross_account_memory_count: 1,
              },
            },
          ],
          total: 1,
          source: "sqlite",
          api_version: "v1",
        });
      }
      if (url.endsWith("/api/v1/benchmarks/runs/run-shared-mem")) {
        return jsonResponse({
          run_id: "run-shared-mem",
          mode: "shared_memory",
          status: "completed",
          metrics: { total_events: 1, signals_emitted: 0 },
          progress: 1,
        });
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/benchmarks/experiments/exp-1");

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /Evaluate Experiment/i }),
      ).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Evaluate Experiment/i }),
    );

    await waitFor(() => {
      expect(screen.getByText(/Full Metric Delta Table/i)).toBeInTheDocument();
    });

    const anchorClickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    fireEvent.click(screen.getByRole("button", { name: /Export JSON/i }));
    await waitFor(() => {
      expect(createObjectURL).toHaveBeenCalledTimes(1);
    });

    fireEvent.click(screen.getByRole("button", { name: /Export CSV/i }));
    await waitFor(() => {
      expect(createObjectURL).toHaveBeenCalledTimes(2);
    });

    fireEvent.click(screen.getByRole("button", { name: /Export MD/i }));
    await waitFor(() => {
      expect(createObjectURL).toHaveBeenCalledTimes(3);
    });
    expect(anchorClickSpy).toHaveBeenCalledTimes(3);

    renderRoute("/benchmarks/runs/run-shared-mem");

    await waitFor(() => {
      expect(screen.getByText("evt-trace-0")).toBeInTheDocument();
    });
    expect(
      screen.getByText(/Partial Agent Coverage Notice/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByText("evt-trace-0"));
    expect(screen.getByText("Common Context Digest")).toBeInTheDocument();
  });
});
