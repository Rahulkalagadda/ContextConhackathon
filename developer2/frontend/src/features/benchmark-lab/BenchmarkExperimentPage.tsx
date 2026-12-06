import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  CopyableId,
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/StatePanels";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ApiClientError } from "@/lib/api-client";
import { formatUtcTimestamp, labelize, truncateId } from "@/lib/formatters";
import type { SignalSeverity } from "@/types/contracts";
import { getBenchmarkExperiment } from "./api";
import { evaluateExperiment, getExperimentEvaluation } from "./evaluation-api";

export function BenchmarkExperimentPage() {
  const { experimentId = "" } = useParams<{ experimentId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [minSeverity, setMinSeverity] = useState<SignalSeverity>("medium");
  const [forceRegenerate, setForceRegenerate] = useState(false);
  const [evalError, setEvalError] = useState<string | null>(null);

  const experimentQuery = useQuery({
    queryKey: ["benchmark-experiment", experimentId],
    queryFn: ({ signal }) => getBenchmarkExperiment(experimentId, signal),
    enabled: Boolean(experimentId),
  });

  const existingEvalQuery = useQuery({
    queryKey: ["experiment-evaluation", experimentId],
    queryFn: async ({ signal }) => {
      try {
        return await getExperimentEvaluation(experimentId, signal);
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 404) {
          return null;
        }
        throw err;
      }
    },
    enabled: Boolean(experimentId),
  });

  const evaluateMutation = useMutation({
    mutationFn: () =>
      evaluateExperiment(experimentId, {
        min_alert_severity: minSeverity,
        force_regenerate: forceRegenerate,
      }),
    onMutate: () => setEvalError(null),
    onSuccess: (report) => {
      void queryClient.invalidateQueries({
        queryKey: ["experiment-evaluation", experimentId],
      });
      void queryClient.invalidateQueries({ queryKey: ["evaluation-reports"] });
      navigate(`/benchmarks/evaluations/${report.report_id}`);
    },
    onError: (err) => {
      setEvalError(
        err instanceof ApiClientError
          ? `${err.errorCode ? `[${err.errorCode}] ` : ""}${err.message}`
          : err instanceof Error
            ? err.message
            : "Failed to evaluate experiment.",
      );
    },
  });

  if (experimentQuery.isLoading) {
    return (
      <LoadingState
        label={`Loading paired experiment ${experimentId}...`}
        rows={5}
      />
    );
  }

  if (experimentQuery.isError) {
    return (
      <ErrorState
        title="Failed to load benchmark experiment"
        message={
          experimentQuery.error instanceof Error
            ? experimentQuery.error.message
            : "Request to /api/v1/benchmarks/experiments/:id failed."
        }
        onRetry={() => void experimentQuery.refetch()}
      />
    );
  }

  const exp = experimentQuery.data;
  if (!exp) {
    return (
      <EmptyState
        title="Experiment not found"
        description={`No paired experiment exists for ${experimentId}.`}
      />
    );
  }

  const existingReport = existingEvalQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            to="/benchmarks"
            className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Benchmark Lab
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-2.5">
            <h1 className="font-mono text-lg font-semibold text-slate-50">
              {exp.experiment_id}
            </h1>
            <StatusBadge
              value={exp.agent_coverage.partial_coverage ? "partial" : "resolved"}
              label={
                exp.agent_coverage.partial_coverage
                  ? "partial_coverage"
                  : "full_coverage"
              }
            />
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Execution model:{" "}
            <span className="font-mono text-slate-300">
              {exp.execution_model}
            </span>{" "}
            · Dataset:{" "}
            <span className="font-mono text-slate-300">
              {String(exp.dataset_metadata.dataset_id ?? "unknown")}
            </span>
          </p>
        </div>
      </div>

      {exp.agent_coverage.partial_coverage ? (
        <div className="rounded-lg border border-amber-500/35 bg-amber-950/20 p-4 text-xs text-amber-100">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <div>
              <div className="font-semibold text-amber-200">
                Partial Agent Coverage
              </div>
              <p className="mt-1 text-amber-200/80">
                Active agents:{" "}
                <span className="font-mono">
                  {exp.agent_coverage.available_agents.join(", ")}
                </span>
                . Unavailable agents:{" "}
                <span className="font-mono">
                  {exp.agent_coverage.unavailable_agents.join(", ")}
                </span>
                . Evaluation metrics isolate unsupported event types honestly.
              </p>
            </div>
          </div>
        </div>
      ) : null}

      {/* Paired Run Cards */}
      <div className="grid gap-4 md:grid-cols-2">
        {[
          {
            title: "Run A — No Memory (Baseline)",
            run: exp.run_no_memory,
            summary: exp.execution_summaries.no_memory,
            hash: exp.replay_output_hashes.no_memory,
          },
          {
            title: "Run B — Shared Memory",
            run: exp.run_shared_memory,
            summary: exp.execution_summaries.shared_memory,
            hash: exp.replay_output_hashes.shared_memory,
          },
        ].map((card) => (
          <section
            key={card.run.run_id}
            className="rounded-lg border border-slate-800 bg-slate-900/60 p-4"
          >
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-100">
                {card.title}
              </h2>
              <StatusBadge value={card.run.status} />
            </div>

            <div className="mt-3 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Run ID</span>
                <Link
                  to={`/benchmarks/runs/${card.run.run_id}`}
                  className="font-mono text-blue-300 hover:underline"
                >
                  {truncateId(card.run.run_id, 24)}
                </Link>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Replay Output Hash</span>
                {card.hash ? (
                  <CopyableId value={card.hash} maxLen={18} />
                ) : (
                  <span className="font-mono text-slate-500">N/A</span>
                )}
              </div>
              {Object.entries(card.summary).map(([key, val]) => (
                <div key={key} className="flex items-center justify-between">
                  <span className="text-slate-400">{labelize(key)}</span>
                  <span className="font-mono text-slate-200">{String(val)}</span>
                </div>
              ))}
            </div>

            <div className="mt-4">
              <Link
                to={`/benchmarks/runs/${card.run.run_id}`}
                className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                Inspect Trace Records <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          </section>
        ))}
      </div>

      {/* Experimental Invariants + Evaluation Controls */}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">
            Experimental Invariants
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Verified parity invariants enforcing that shared-memory retrieval is
            the sole variable between Run A and Run B.
          </p>
          <ul className="mt-3 space-y-2">
            {Object.entries(exp.experimental_invariants).map(([key, val]) => {
              const ok = val === true || val === "identical";
              return (
                <li
                  key={key}
                  className="flex items-center justify-between rounded border border-slate-800/80 bg-slate-950/60 px-3 py-2 text-xs"
                >
                  <span className="text-slate-300">{labelize(key)}</span>
                  <span className="inline-flex items-center gap-1.5 font-mono">
                    {typeof val === "boolean" ? (
                      ok ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                      ) : (
                        <XCircle className="h-3.5 w-3.5 text-rose-400" />
                      )
                    ) : null}
                    <span className={ok ? "text-emerald-300" : "text-slate-200"}>
                      {String(val)}
                    </span>
                  </span>
                </li>
              );
            })}
          </ul>
        </section>

        <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">
            Phase 7 Evaluation & Report Generation
          </h2>

          {existingEvalQuery.isLoading ? (
            <div className="mt-3">
              <LoadingState label="Checking for persisted evaluation report..." rows={2} />
            </div>
          ) : existingEvalQuery.isError ? (
            <div className="mt-3">
              <ErrorState
                title="Failed to check experiment evaluation"
                message={
                  existingEvalQuery.error instanceof Error
                    ? existingEvalQuery.error.message
                    : "Unable to query experiment evaluation status."
                }
                onRetry={() => void existingEvalQuery.refetch()}
              />
            </div>
          ) : existingReport ? (
            <div className="mt-3 rounded border border-emerald-500/30 bg-emerald-950/15 p-3 text-xs">
              <div className="font-semibold text-emerald-200">
                Evaluation Report Available
              </div>
              <div className="mt-1 font-mono text-slate-300">
                {existingReport.report_id} · Generated{" "}
                {formatUtcTimestamp(existingReport.generated_at)}
              </div>
              <Link
                to={`/benchmarks/evaluations/${existingReport.report_id}`}
                className="mt-3 inline-flex items-center gap-1.5 rounded bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
              >
                <BarChart3 className="h-3.5 w-3.5" />
                Open Evaluation Dashboard
              </Link>
            </div>
          ) : (
            <p className="mt-2 text-xs text-slate-400">
              This paired experiment has not been evaluated yet. Choose the
              minimum actionable alert severity and run evaluation against
              isolated dataset ground truth.
            </p>
          )}

          <div className="mt-4 space-y-3 border-t border-slate-800 pt-4">
            <label className="block text-xs text-slate-300">
              <span className="mb-1 block font-medium text-slate-400">
                Minimum Alert Severity Threshold
              </span>
              <select
                aria-label="Minimum Alert Severity"
                value={minSeverity}
                onChange={(e) =>
                  setMinSeverity(e.target.value as SignalSeverity)
                }
                disabled={evaluateMutation.isPending}
                className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
              >
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
                <option value="critical">critical</option>
              </select>
            </label>

            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={forceRegenerate}
                onChange={(e) => setForceRegenerate(e.target.checked)}
                disabled={evaluateMutation.isPending}
                className="rounded border-slate-700 bg-slate-950 text-blue-500"
              />
              Force regenerate report (even if cached for same parameters)
            </label>

            <button
              type="button"
              disabled={evaluateMutation.isPending}
              onClick={() => evaluateMutation.mutate()}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded bg-blue-600 px-3 py-2 text-xs font-medium text-white transition hover:bg-blue-500 disabled:opacity-50"
            >
              <BarChart3 className="h-3.5 w-3.5" />
              {evaluateMutation.isPending
                ? "Evaluating Against Ground Truth..."
                : existingReport
                  ? "Re-run Evaluation"
                  : "Evaluate Experiment"}
            </button>

            {evalError ? (
              <ErrorState title="Evaluation failed" message={evalError} />
            ) : null}
          </div>
        </section>
      </div>
    </div>
  );
}
