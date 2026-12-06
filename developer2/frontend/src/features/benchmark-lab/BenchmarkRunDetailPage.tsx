import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, ChevronDown, ChevronRight } from "lucide-react";
import { Fragment, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  CopyableId,
  EmptyState,
  ErrorState,
  LoadingState,
  StatCard,
} from "@/components/common/StatePanels";
import { StatusBadge } from "@/components/common/StatusBadge";
import {
  formatMetricNumber,
  formatUtcTimestamp,
  labelize,
  truncateId,
} from "@/lib/formatters";
import { getBenchmarkRun, getBenchmarkRunResults } from "./api";

export function BenchmarkRunDetailPage() {
  const { runId = "" } = useParams<{ runId: string }>();
  const [offset, setOffset] = useState(0);
  const [expandedSeq, setExpandedSeq] = useState<number | null>(null);
  const limit = 25;

  const runQuery = useQuery({
    queryKey: ["benchmark-run", runId],
    queryFn: ({ signal }) => getBenchmarkRun(runId, signal),
    enabled: Boolean(runId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "running" ? 2000 : false;
    },
  });

  const resultsQuery = useQuery({
    queryKey: ["benchmark-run-results", runId, { limit, offset }],
    queryFn: ({ signal }) =>
      getBenchmarkRunResults(runId, { limit, offset }, signal),
    enabled: Boolean(runId),
  });

  if (runQuery.isLoading && resultsQuery.isLoading) {
    return <LoadingState label={`Loading benchmark run ${runId}...`} rows={6} />;
  }

  if (runQuery.isError) {
    return (
      <ErrorState
        title="Failed to load benchmark run"
        message={
          runQuery.error instanceof Error
            ? runQuery.error.message
            : "Unable to fetch benchmark run metadata."
        }
        onRetry={() => void runQuery.refetch()}
      />
    );
  }

  const run = runQuery.data;
  const results = resultsQuery.data;
  if (!run) {
    return (
      <EmptyState
        title="Benchmark run not found"
        description={`No benchmark run record was returned for ${runId}.`}
      />
    );
  }

  const metricEntries = Object.entries(run.metrics);
  const coverage = results?.agent_coverage;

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
              {run.run_id}
            </h1>
            <StatusBadge value={run.mode} />
            <StatusBadge value={run.status} />
          </div>
        </div>
        <div className="text-right text-xs text-slate-400">
          {results?.replay_output_hash ? (
            <div>
              <span className="mr-2 uppercase tracking-wider text-slate-500">
                Replay Hash
              </span>
              <CopyableId value={results.replay_output_hash} maxLen={20} />
            </div>
          ) : null}
        </div>
      </div>

      {/* Coverage Banner */}
      {coverage?.partial_coverage ? (
        <div className="rounded-lg border border-amber-500/35 bg-amber-950/20 p-4 text-xs text-amber-100">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <div>
              <div className="font-semibold text-amber-200">
                Partial Agent Coverage Notice
              </div>
              <p className="mt-1 text-amber-200/80">
                Available agents:{" "}
                <span className="font-mono">
                  {coverage.available_agents.join(", ") || "none"}
                </span>
                . Unavailable agents:{" "}
                <span className="font-mono">
                  {coverage.unavailable_agents.join(", ") || "none"}
                </span>
                . Unsupported event types (
                <span className="font-mono">
                  {coverage.unsupported_event_types.join(", ")}
                </span>
                ) were recorded cleanly without fabricating agent signals.
              </p>
            </div>
          </div>
        </div>
      ) : null}

      {/* Top Scalar Metrics */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Progress"
          value={`${Math.round(run.progress * 100)}%`}
          tone="blue"
        />
        <StatCard
          label="Trace Count"
          value={results ? String(results.total) : "..."}
          hint={
            results?.dataset_metadata?.dataset_id
              ? `Dataset: ${String(results.dataset_metadata.dataset_id)}`
              : undefined
          }
        />
        {metricEntries.slice(0, 6).map(([key, val]) => (
          <StatCard
            key={key}
            label={labelize(key)}
            value={
              typeof val === "number"
                ? formatMetricNumber(val, Number.isInteger(val) ? 0 : 3)
                : val === null
                  ? "N/A"
                  : String(val)
            }
          />
        ))}
      </div>

      {/* Replay Trace Table */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-100">
            Replay Execution Trace Records
          </h2>
          {results ? (
            <span className="font-mono text-xs text-slate-400">
              Source: {results.source} ({results.total} records)
            </span>
          ) : null}
        </div>

        {resultsQuery.isLoading ? (
          <LoadingState label="Loading replay trace records..." rows={5} />
        ) : resultsQuery.isError ? (
          <ErrorState
            title="Failed to load replay traces"
            message={
              resultsQuery.error instanceof Error
                ? resultsQuery.error.message
                : "Request to /benchmarks/runs/:runId/results failed."
            }
            onRetry={() => void resultsQuery.refetch()}
          />
        ) : !results || results.items.length === 0 ? (
          <EmptyState
            title="No trace records persisted"
            description="No replay trace entries were returned for this benchmark run."
          />
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900/60">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 bg-slate-950/70 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                    <th className="px-3 py-3">#</th>
                    <th className="px-3 py-3">Timestamp</th>
                    <th className="px-3 py-3">Event ID</th>
                    <th className="px-3 py-3">Account</th>
                    <th className="px-3 py-3">Agent</th>
                    <th className="px-3 py-3">Execution</th>
                    <th className="px-3 py-3">Signals</th>
                    <th className="px-3 py-3">Retrieval</th>
                    <th className="px-3 py-3">Mapped / X-Acct</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {results.items.map((trace) => {
                    const isExpanded = expandedSeq === trace.sequence_index;
                    return (
                      <Fragment key={trace.sequence_index}>
                        <tr
                          onClick={() =>
                            setExpandedSeq(
                              isExpanded ? null : trace.sequence_index,
                            )
                          }
                          className="cursor-pointer transition hover:bg-slate-800/40"
                        >
                          <td className="px-3 py-2.5 font-mono text-slate-300">
                            <span className="inline-flex items-center gap-1">
                              {isExpanded ? (
                                <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
                              ) : (
                                <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
                              )}
                              {trace.sequence_index}
                            </span>
                          </td>
                          <td className="px-3 py-2.5 font-mono text-slate-400">
                            {formatUtcTimestamp(trace.event_timestamp)}
                          </td>
                          <td className="px-3 py-2.5 font-mono text-slate-200">
                            {truncateId(trace.event_id, 18)}
                          </td>
                          <td className="px-3 py-2.5 font-mono text-slate-300">
                            {trace.account_id}
                          </td>
                          <td className="px-3 py-2.5 font-mono text-slate-300">
                            {trace.agent_id ?? "N/A"}
                          </td>
                          <td className="px-3 py-2.5">
                            <StatusBadge value={trace.execution_status} />
                          </td>
                          <td className="px-3 py-2.5 font-mono text-slate-200">
                            {trace.signals.length}
                          </td>
                          <td className="px-3 py-2.5">
                            <StatusBadge
                              value={trace.retrieval.status}
                              label={`${trace.retrieval.status} (${trace.retrieval.retrieved_count})`}
                            />
                          </td>
                          <td className="px-3 py-2.5 font-mono text-slate-300">
                            {trace.context_provenance.memory_records_mapped_to_agent}{" "}
                            /{" "}
                            {trace.context_provenance.cross_account_memory_count}
                          </td>
                        </tr>
                        {isExpanded ? (
                          <tr
                            key={`${trace.sequence_index}-details`}
                            className="bg-slate-950/70"
                          >
                            <td colSpan={9} className="px-4 py-3">
                              <div className="grid gap-4 md:grid-cols-2">
                                <div>
                                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                                    Context & Retrieval Provenance
                                  </div>
                                  <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
                                    <dt className="text-slate-500">
                                      Common Context Digest
                                    </dt>
                                    <dd className="font-mono text-slate-200">
                                      {truncateId(
                                        trace.context_provenance
                                          .common_context_digest,
                                        20,
                                      )}
                                    </dd>
                                    <dt className="text-slate-500">
                                      Prior Events (Txn / Support / MFA)
                                    </dt>
                                    <dd className="font-mono text-slate-200">
                                      {
                                        trace.context_provenance
                                          .prior_same_account_events
                                      }{" "}
                                      ({trace.context_provenance.prior_transactions}
                                      /
                                      {
                                        trace.context_provenance
                                          .prior_support_events
                                      }
                                      /{trace.context_provenance.prior_mfa_events}
                                      )
                                    </dd>
                                    <dt className="text-slate-500">
                                      Query Evidence Keys
                                    </dt>
                                    <dd className="font-mono text-slate-200">
                                      {trace.retrieval.query_evidence_keys.join(
                                        ", ",
                                      ) || "None"}
                                    </dd>
                                    <dt className="text-slate-500">
                                      Retrieved Namespaces
                                    </dt>
                                    <dd className="font-mono text-slate-200">
                                      {trace.retrieval.retrieved_namespaces.join(
                                        ", ",
                                      ) || "None"}
                                    </dd>
                                  </dl>
                                </div>
                                <div>
                                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                                    Emitted Signals ({trace.signals.length})
                                  </div>
                                  {trace.signals.length === 0 ? (
                                    <p className="mt-2 text-xs text-slate-400">
                                      No signals emitted for this event.
                                    </p>
                                  ) : (
                                    <ul className="mt-2 space-y-1.5">
                                      {trace.signals.map((sig) => (
                                        <li
                                          key={sig.signal_id}
                                          className="rounded border border-slate-800 bg-slate-900 p-2 text-xs"
                                        >
                                          <div className="flex flex-wrap items-center gap-2">
                                            <StatusBadge value={sig.severity} />
                                            <span className="font-mono text-slate-100">
                                              {sig.signal_type}
                                            </span>
                                            <StatusBadge
                                              value={sig.recommended_action}
                                            />
                                            <span className="font-mono text-slate-400">
                                              conf={sig.confidence.toFixed(2)}
                                            </span>
                                          </div>
                                          <div className="mt-1 text-[11px] text-slate-400">
                                            {sig.evidence
                                              .map(
                                                (ev) => `${ev.key}=${ev.value}`,
                                              )
                                              .join(" · ")}
                                          </div>
                                        </li>
                                      ))}
                                    </ul>
                                  )}
                                </div>
                              </div>
                            </td>
                          </tr>
                        ) : null}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {results.total > limit ? (
              <div className="flex items-center justify-between border-t border-slate-800 px-4 py-2.5 text-xs text-slate-400">
                <span>
                  Showing {offset + 1}–{Math.min(offset + limit, results.total)}{" "}
                  of {results.total} traces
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
                    disabled={offset + limit >= results.total}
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
    </div>
  );
}
