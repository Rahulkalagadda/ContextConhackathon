import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, FlaskConical, Play, Split } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  CopyableId,
  EmptyState,
  ErrorState,
  LoadingState,
  StatCard,
} from "@/components/common/StatePanels";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ApiClientError } from "@/lib/api-client";
import {
  formatMetricNumber,
  formatUtcTimestamp,
  truncateId,
} from "@/lib/formatters";
import type { BenchmarkMode, BenchmarkStatus } from "@/types/contracts";
import {
  createBenchmarkComparison,
  createBenchmarkRun,
  listBenchmarkRuns,
} from "./api";
import {
  listCanonicalEvaluationDatasets,
  listEvaluationReports,
} from "./evaluation-api";

export function BenchmarkOverviewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [selectedDataset, setSelectedDataset] = useState("generated");
  const [singleMode, setSingleMode] = useState<BenchmarkMode>("shared_memory");
  const [requireAllAgents, setRequireAllAgents] = useState(false);
  const [maxRetrievalResults, setMaxRetrievalResults] = useState(5);

  const [modeFilter, setModeFilter] = useState<BenchmarkMode | "">("");
  const [statusFilter, setStatusFilter] = useState<BenchmarkStatus | "">("");
  const [datasetFilter, setDatasetFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const limit = 20;

  const [actionError, setActionError] = useState<string | null>(null);

  const datasetsQuery = useQuery({
    queryKey: ["evaluation-datasets"],
    queryFn: ({ signal }) => listCanonicalEvaluationDatasets(signal),
  });

  useEffect(() => {
    const firstDataset = datasetsQuery.data?.datasets[0]?.dataset_id;
    if (
      firstDataset &&
      !datasetsQuery.data?.datasets.some((d) => d.dataset_id === selectedDataset)
    ) {
      setSelectedDataset(firstDataset);
    }
  }, [datasetsQuery.data, selectedDataset]);

  const runsQuery = useQuery({
    queryKey: [
      "benchmark-runs",
      { modeFilter, statusFilter, datasetFilter, limit, offset },
    ],
    queryFn: ({ signal }) =>
      listBenchmarkRuns(
        {
          mode: modeFilter,
          status: statusFilter,
          datasetId: datasetFilter.trim(),
          limit,
          offset,
        },
        signal,
      ),
  });

  const reportsQuery = useQuery({
    queryKey: ["evaluation-reports", { limit: 15, offset: 0 }],
    queryFn: ({ signal }) =>
      listEvaluationReports({ limit: 15, offset: 0 }, signal),
  });

  const singleRunMutation = useMutation({
    mutationFn: () =>
      createBenchmarkRun({
        dataset_id: selectedDataset,
        mode: singleMode,
        require_all_agents: requireAllAgents,
        max_retrieval_results: maxRetrievalResults,
      }),
    onMutate: () => setActionError(null),
    onSuccess: (run) => {
      void queryClient.invalidateQueries({ queryKey: ["benchmark-runs"] });
      navigate(`/benchmarks/runs/${run.run_id}`);
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError
          ? `${err.errorCode ? `[${err.errorCode}] ` : ""}${err.message}`
          : err instanceof Error
            ? err.message
            : "Failed to execute benchmark run.",
      );
    },
  });

  const compareMutation = useMutation({
    mutationFn: () =>
      createBenchmarkComparison({
        dataset_id: selectedDataset,
        require_all_agents: requireAllAgents,
        max_retrieval_results: maxRetrievalResults,
      }),
    onMutate: () => setActionError(null),
    onSuccess: (experiment) => {
      void queryClient.invalidateQueries({ queryKey: ["benchmark-runs"] });
      navigate(`/benchmarks/experiments/${experiment.experiment_id}`);
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError
          ? `${err.errorCode ? `[${err.errorCode}] ` : ""}${err.message}`
          : err instanceof Error
            ? err.message
            : "Failed to execute paired A/B comparison.",
      );
    },
  });

  const isExecuting = singleRunMutation.isPending || compareMutation.isPending;
  const datasets = datasetsQuery.data?.datasets ?? [];
  const selectedDatasetMeta = datasets.find(
    (item) => item.dataset_id === selectedDataset,
  );
  const runs = runsQuery.data?.items ?? [];
  const totalRuns = runsQuery.data?.total ?? 0;
  const reports = reportsQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-blue-400">
            <FlaskConical className="h-3.5 w-3.5" />
            Benchmark & Evaluation Lab
          </div>
          <h1 className="mt-1 text-xl font-semibold text-slate-50">
            A/B Replay Runner & Evaluation Reports
          </h1>
          <p className="mt-1 max-w-3xl text-xs text-slate-400">
            Execute deterministic replays over canonical datasets in{" "}
            <code className="font-mono text-slate-300">no_memory</code> vs{" "}
            <code className="font-mono text-slate-300">shared_memory</code>{" "}
            modes, inspect trace provenance, and evaluate detection & timing
            metrics against isolated ground truth.
          </p>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          label="Canonical Datasets"
          value={
            datasetsQuery.isLoading ? "..." : String(datasets.length)
          }
          hint={
            datasetsQuery.data?.allowlist
              ? `Allowlist: ${datasetsQuery.data.allowlist.join(", ")}`
              : "Loaded from /evaluation-datasets"
          }
        />
        <StatCard
          label="Recorded Benchmark Runs"
          value={runsQuery.isLoading ? "..." : String(totalRuns)}
          hint="Filtered total in backend store"
        />
        <StatCard
          label="Persisted Evaluation Reports"
          value={
            reportsQuery.isLoading
              ? "..."
              : String(reportsQuery.data?.total ?? 0)
          }
          hint="Exportable JSON, CSV, and Markdown reports"
          tone="blue"
        />
      </div>

      {/* Canonical dataset + launch controls */}
      <div className="grid gap-4 lg:grid-cols-3">
        <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 lg:col-span-2">
          <h2 className="text-sm font-semibold text-slate-100">
            1. Select Canonical Dataset & Execution Settings
          </h2>
          {datasetsQuery.isLoading ? (
            <div className="mt-3">
              <LoadingState label="Loading canonical evaluation datasets..." rows={2} />
            </div>
          ) : datasetsQuery.isError ? (
            <div className="mt-3">
              <ErrorState
                title="Failed to load canonical datasets"
                message={
                  datasetsQuery.error instanceof Error
                    ? datasetsQuery.error.message
                    : "Unable to fetch /api/v1/benchmarks/evaluation-datasets."
                }
                onRetry={() => void datasetsQuery.refetch()}
              />
            </div>
          ) : datasets.length === 0 ? (
            <div className="mt-3">
              <EmptyState
                title="No canonical datasets registered"
                description="Generate or register a canonical dataset matching the evaluation allowlist before starting a benchmark replay."
              />
            </div>
          ) : (
            <div className="mt-4 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-xs text-slate-300">
                  <span className="mb-1 block font-medium text-slate-400">
                    Canonical Dataset
                  </span>
                  <select
                    aria-label="Canonical Dataset"
                    value={selectedDataset}
                    onChange={(e) => setSelectedDataset(e.target.value)}
                    disabled={isExecuting}
                    className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
                  >
                    {datasets.map((ds) => (
                      <option key={ds.dataset_id} value={ds.dataset_id}>
                        {ds.dataset_id} ({ds.event_count} events)
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block text-xs text-slate-300">
                  <span className="mb-1 block font-medium text-slate-400">
                    Max Retrieval Results (1–20)
                  </span>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={maxRetrievalResults}
                    onChange={(e) =>
                      setMaxRetrievalResults(
                        Math.min(20, Math.max(1, Number(e.target.value) || 5)),
                      )
                    }
                    disabled={isExecuting}
                    className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
                  />
                </label>
              </div>

              {selectedDatasetMeta ? (
                <div className="grid gap-2 rounded border border-slate-800 bg-slate-950/70 p-3 text-xs sm:grid-cols-3">
                  <div>
                    <div className="text-[11px] uppercase text-slate-500">
                      Event Count
                    </div>
                    <div className="mt-0.5 font-mono text-slate-200">
                      {selectedDatasetMeta.event_count}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] uppercase text-slate-500">
                      Manifest ID
                    </div>
                    <div className="mt-0.5 font-mono text-slate-200">
                      {selectedDatasetMeta.manifest_id ?? "N/A"}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] uppercase text-slate-500">
                      Dataset SHA-256
                    </div>
                    <div className="mt-0.5">
                      <CopyableId
                        value={selectedDatasetMeta.events_sha256}
                        maxLen={18}
                      />
                    </div>
                  </div>
                </div>
              ) : null}

              <label className="flex items-start gap-2 rounded border border-slate-800/80 bg-slate-950/50 p-3 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={requireAllAgents}
                  onChange={(e) => setRequireAllAgents(e.target.checked)}
                  disabled={isExecuting}
                  className="mt-0.5 rounded border-slate-700 bg-slate-950 text-blue-500"
                />
                <span>
                  <span className="font-medium text-slate-200">
                    Require all 4 SentinelX agents
                  </span>
                  <span className="block text-[11px] text-slate-400">
                    Leave unchecked for standalone Developer 2 runs (Transaction &
                    Support Agents active; Login & Device Agents reported as
                    explicit partial coverage).
                  </span>
                </span>
              </label>
            </div>
          )}
        </section>

        <section className="flex flex-col justify-between rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <div className="space-y-4">
            <h2 className="text-sm font-semibold text-slate-100">
              2. Execute Replay
            </h2>

            <div className="space-y-2 rounded border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-xs font-medium text-slate-200">
                Paired A/B Comparison
              </div>
              <p className="text-[11px] text-slate-400">
                Runs identical dataset & rules sequentially under{" "}
                <code className="font-mono text-slate-300">no_memory</code> and{" "}
                <code className="font-mono text-slate-300">shared_memory</code>{" "}
                and generates an experiment workspace.
              </p>
              <button
                type="button"
                disabled={isExecuting || datasets.length === 0}
                onClick={() => compareMutation.mutate()}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded bg-blue-600 px-3 py-2 text-xs font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Split className="h-3.5 w-3.5" />
                {compareMutation.isPending
                  ? "Running Paired A/B Replay..."
                  : "Run Paired A/B Comparison"}
              </button>
            </div>

            <div className="space-y-2 rounded border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-xs font-medium text-slate-200">
                Single Mode Benchmark
              </div>
              <label className="block text-xs text-slate-300">
                <span className="sr-only">Benchmark Mode</span>
                <select
                  aria-label="Single Run Mode"
                  value={singleMode}
                  onChange={(e) =>
                    setSingleMode(e.target.value as BenchmarkMode)
                  }
                  disabled={isExecuting}
                  className="w-full rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
                >
                  <option value="no_memory">no_memory</option>
                  <option value="shared_memory">shared_memory</option>
                </select>
              </label>
              <button
                type="button"
                disabled={isExecuting || datasets.length === 0}
                onClick={() => singleRunMutation.mutate()}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-100 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" />
                {singleRunMutation.isPending
                  ? "Executing Replay..."
                  : "Run Single Benchmark"}
              </button>
            </div>
          </div>

          {actionError ? (
            <div className="mt-3">
              <ErrorState title="Benchmark execution failed" message={actionError} />
            </div>
          ) : null}
        </section>
      </div>

      {/* Benchmark Runs Table */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-slate-100">
            Benchmark Runs
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter Runs by Mode"
              value={modeFilter}
              onChange={(e) => {
                setModeFilter(e.target.value as BenchmarkMode | "");
                setOffset(0);
              }}
              className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="">All modes</option>
              <option value="no_memory">no_memory</option>
              <option value="shared_memory">shared_memory</option>
            </select>
            <select
              aria-label="Filter Runs by Status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as BenchmarkStatus | "");
                setOffset(0);
              }}
              className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="">All statuses</option>
              <option value="completed">completed</option>
              <option value="running">running</option>
              <option value="queued">queued</option>
              <option value="failed">failed</option>
            </select>
            <input
              type="text"
              aria-label="Filter Runs by Dataset ID"
              placeholder="Dataset ID..."
              value={datasetFilter}
              onChange={(e) => {
                setDatasetFilter(e.target.value);
                setOffset(0);
              }}
              className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>

        {runsQuery.isLoading ? (
          <LoadingState label="Loading benchmark runs..." rows={4} />
        ) : runsQuery.isError ? (
          <ErrorState
            title="Failed to load benchmark runs"
            message={
              runsQuery.error instanceof Error
                ? runsQuery.error.message
                : "Request to /api/v1/benchmarks/runs failed."
            }
            onRetry={() => void runsQuery.refetch()}
          />
        ) : runs.length === 0 ? (
          <EmptyState
            title="No benchmark runs recorded"
            description="Launch a Single Benchmark or Paired A/B Comparison above to create persisted replay runs."
          />
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900/60">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 bg-slate-950/70 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                    <th className="px-4 py-3">Run ID</th>
                    <th className="px-4 py-3">Mode</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Progress</th>
                    <th className="px-4 py-3">Events / Signals</th>
                    <th className="px-4 py-3 text-right">Inspect</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {runs.map((run) => {
                    const eventsVal =
                      typeof run.metrics.total_events === "number"
                        ? run.metrics.total_events
                        : null;
                    const signalsVal =
                      typeof run.metrics.signals_emitted === "number"
                        ? run.metrics.signals_emitted
                        : null;
                    return (
                      <tr
                        key={run.run_id}
                        className="transition hover:bg-slate-800/40"
                      >
                        <td className="px-4 py-3">
                          <Link
                            to={`/benchmarks/runs/${run.run_id}`}
                            className="font-mono font-medium text-blue-300 hover:text-blue-200 hover:underline"
                          >
                            {truncateId(run.run_id, 24)}
                          </Link>
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge value={run.mode} />
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge value={run.status} />
                        </td>
                        <td className="px-4 py-3 font-mono text-slate-300">
                          {Math.round(run.progress * 100)}%
                        </td>
                        <td className="px-4 py-3 font-mono text-slate-300">
                          {formatMetricNumber(eventsVal, 0)} events /{" "}
                          {formatMetricNumber(signalsVal, 0)} signals
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Link
                            to={`/benchmarks/runs/${run.run_id}`}
                            className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
                          >
                            Inspect <ArrowRight className="h-3 w-3" />
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {totalRuns > limit ? (
              <div className="flex items-center justify-between border-t border-slate-800 px-4 py-2.5 text-xs text-slate-400">
                <span>
                  Showing {offset + 1}–{Math.min(offset + limit, totalRuns)} of{" "}
                  {totalRuns}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={offset === 0}
                    onClick={() => setOffset((o) => Math.max(0, o - limit))}
                    className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={offset + limit >= totalRuns}
                    onClick={() => setOffset((o) => o + limit)}
                    className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            ) : null}
          </div>
        )}
      </section>

      {/* Persisted Evaluation Reports Table */}
      <section className="space-y-3">
        <h2 className="text-sm font-semibold text-slate-100">
          Persisted Evaluation Reports
        </h2>
        {reportsQuery.isLoading ? (
          <LoadingState label="Loading evaluation reports..." rows={3} />
        ) : reportsQuery.isError ? (
          <ErrorState
            title="Failed to load evaluation reports"
            message={
              reportsQuery.error instanceof Error
                ? reportsQuery.error.message
                : "Request to /api/v1/benchmarks/evaluations failed."
            }
            onRetry={() => void reportsQuery.refetch()}
          />
        ) : reports.length === 0 ? (
          <EmptyState
            title="No evaluation reports yet"
            description="Run a Paired A/B Comparison, then click Evaluate Experiment to generate and persist a comparative evaluation report."
          />
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900/60">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 bg-slate-950/70 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                    <th className="px-4 py-3">Report ID</th>
                    <th className="px-4 py-3">Experiment</th>
                    <th className="px-4 py-3">Dataset</th>
                    <th className="px-4 py-3">Coverage</th>
                    <th className="px-4 py-3">Generated At</th>
                    <th className="px-4 py-3 text-right">Dashboard</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {reports.map((report) => (
                    <tr
                      key={report.report_id}
                      className="transition hover:bg-slate-800/40"
                    >
                      <td className="px-4 py-3">
                        <Link
                          to={`/benchmarks/evaluations/${report.report_id}`}
                          className="font-mono font-medium text-blue-300 hover:text-blue-200 hover:underline"
                        >
                          {truncateId(report.report_id, 22)}
                        </Link>
                      </td>
                      <td className="px-4 py-3">
                        <Link
                          to={`/benchmarks/experiments/${report.experiment_id}`}
                          className="font-mono text-slate-300 hover:text-blue-300 hover:underline"
                        >
                          {truncateId(report.experiment_id, 22)}
                        </Link>
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-300">
                        {report.dataset_id}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge
                          value={
                            report.coverage_status === "partial_coverage"
                              ? "partial"
                              : "resolved"
                          }
                          label={report.coverage_status}
                        />
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-400">
                        {formatUtcTimestamp(report.generated_at)}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Link
                          to={`/benchmarks/evaluations/${report.report_id}`}
                          className="inline-flex items-center gap-1 rounded border border-blue-500/40 bg-blue-500/15 px-2.5 py-1 text-xs font-medium text-blue-200 transition hover:bg-blue-500/25"
                        >
                          Open Report <ArrowRight className="h-3 w-3" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
