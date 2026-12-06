import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Database, Lock } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { ScoreComponentsChart } from "@/components/charts/ScoreComponentsChart";
import {
  CopyableId,
  ErrorState,
  LoadingState,
} from "@/components/common/StatePanels";
import { StatusBadge } from "@/components/common/StatusBadge";
import { getAuditDetail } from "@/features/decision-audit/api";
import { formatUtcTimestamp } from "@/lib/formatters";

export function AuditDetailPage() {
  const { traceId = "" } = useParams();

  const detailQuery = useQuery({
    queryKey: ["audit-detail", traceId],
    queryFn: ({ signal }) => getAuditDetail(traceId, signal),
    enabled: Boolean(traceId),
  });

  if (detailQuery.isLoading) {
    return (
      <LoadingState label={`Loading audit trace ${traceId}...`} rows={6} />
    );
  }

  if (detailQuery.isError) {
    return (
      <div className="space-y-4">
        <Link
          to="/audit"
          className="inline-flex items-center gap-1.5 text-xs text-blue-300 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Decision Audit
        </Link>
        <ErrorState
          title="Unable to load decision audit detail"
          message={
            detailQuery.error instanceof Error
              ? detailQuery.error.message
              : "Request failed."
          }
          onRetry={() => void detailQuery.refetch()}
        />
      </div>
    );
  }

  const data = detailQuery.data;
  if (!data) return null;

  const {
    audit,
    evidence,
    unresolved_event_ids,
    unresolved_signal_ids,
    evidence_source,
    evidence_availability,
  } = data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          to="/audit"
          className="inline-flex items-center gap-1.5 text-xs text-blue-300 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Decision Audit
        </Link>
        <span className="inline-flex items-center gap-1.5 rounded border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-300">
          <Lock className="h-3 w-3 text-emerald-300" />
          Read-Only Immutable Record
        </span>
      </div>

      {/* 1. Decision Summary & 2. Trace Identifiers */}
      <section className="rounded-lg border border-slate-800 bg-slate-900/75 p-5">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="font-mono text-base font-semibold text-slate-50">
                {audit.trace_id}
              </span>
              <StatusBadge value={audit.recommendation} />
              <span className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-200">
                {audit.rule_version}
              </span>
            </div>
            <div className="text-xs text-slate-400">
              Created At:{" "}
              <code className="text-slate-200">
                {formatUtcTimestamp(audit.created_at)}
              </code>
            </div>
          </div>

          <StatusBadge value={evidence_availability.resolution_status} />
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <div className="rounded border border-slate-800 bg-slate-950/60 p-3.5 text-xs">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Evaluated Event IDs ({audit.event_ids.length})
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {audit.event_ids.length === 0 ? (
                <span className="text-slate-500">None</span>
              ) : (
                audit.event_ids.map((eid) => (
                  <CopyableId key={eid} value={eid} maxLen={22} />
                ))
              )}
            </div>
          </div>

          <div className="rounded border border-slate-800 bg-slate-950/60 p-3.5 text-xs">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Evaluated Signal IDs ({audit.signal_ids.length})
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {audit.signal_ids.length === 0 ? (
                <span className="text-slate-500">None</span>
              ) : (
                audit.signal_ids.map((sid) => (
                  <CopyableId key={sid} value={sid} maxLen={22} />
                ))
              )}
            </div>
          </div>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* 6. Score Components */}
        <section className="rounded-lg border border-slate-800 bg-slate-900/70 p-5 lg:col-span-7">
          <h2 className="text-sm font-semibold text-slate-100">
            Score Components
          </h2>
          <div className="mt-4">
            <ScoreComponentsChart scoreComponents={audit.score_components} />
          </div>
        </section>

        {/* 5. Memory References */}
        <section className="rounded-lg border border-slate-800 bg-slate-900/70 p-5 lg:col-span-5">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-blue-300" />
            <h2 className="text-sm font-semibold text-slate-100">
              Memory References ({audit.memory_refs.length})
            </h2>
          </div>

          {audit.memory_refs.length === 0 ? (
            <p className="mt-3 text-xs text-slate-400">
              No shared-memory references were recorded on this decision audit
              trace.
            </p>
          ) : (
            <ul className="mt-3 space-y-2.5">
              {audit.memory_refs.map((mem) => {
                const isConfirmed =
                  mem.namespace === "SentinelX-Confirmed-Patterns";
                return (
                  <li
                    key={`${mem.namespace}-${mem.memory_id}`}
                    className="rounded border border-slate-800 bg-slate-950/60 p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <StatusBadge value={mem.namespace} />
                      <span className="text-[11px] text-slate-400">
                        {isConfirmed
                          ? "Verified Confirmed Pattern"
                          : "Provisional Raw Signal"}
                      </span>
                    </div>
                    <div className="mt-1.5 font-mono text-slate-100">
                      {mem.memory_id}
                    </div>
                    <p className="mt-1 text-slate-300">{mem.summary}</p>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>

      {/* 3. Related Events & 4. Generated Signals */}
      <section className="rounded-lg border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-100">
            Evidence Provenance ({evidence_source})
          </h2>
          <span className="text-xs text-slate-400">
            {evidence_availability.detail}
          </span>
        </div>

        {unresolved_event_ids.length > 0 || unresolved_signal_ids.length > 0 ? (
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            {unresolved_event_ids.length > 0 ? (
              <div className="rounded border border-amber-500/35 bg-amber-950/20 p-3 text-xs">
                <div className="font-semibold text-amber-300">
                  Unresolved Event IDs ({unresolved_event_ids.length})
                </div>
                <div className="mt-1 font-mono text-amber-200">
                  {unresolved_event_ids.join(", ")}
                </div>
              </div>
            ) : null}
            {unresolved_signal_ids.length > 0 ? (
              <div className="rounded border border-amber-500/35 bg-amber-950/20 p-3 text-xs">
                <div className="font-semibold text-amber-300">
                  Unresolved Signal IDs ({unresolved_signal_ids.length})
                </div>
                <div className="mt-1 font-mono text-amber-200">
                  {unresolved_signal_ids.join(", ")}
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Resolved Events ({evidence.events.length})
            </h3>
            {evidence.events.length === 0 ? (
              <p className="mt-2 text-xs text-slate-400">
                {evidence_availability.events_available
                  ? "No linked events resolved."
                  : "Event evidence provider unavailable."}
              </p>
            ) : (
              <div className="mt-2 space-y-2">
                {evidence.events.map((evt) => (
                  <div
                    key={evt.event_id}
                    className="rounded border border-slate-800 bg-slate-950/60 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-slate-100">
                        {evt.event_id}
                      </span>
                      <StatusBadge value={evt.event_type} />
                    </div>
                    <div className="mt-1 text-[11px] text-slate-400">
                      Account: {evt.account_id} ·{" "}
                      {formatUtcTimestamp(evt.event_timestamp)}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Resolved Signals ({evidence.signals.length})
            </h3>
            {evidence.signals.length === 0 ? (
              <p className="mt-2 text-xs text-slate-400">
                {evidence_availability.signals_available
                  ? "No linked signals resolved."
                  : "Signal evidence provider unavailable."}
              </p>
            ) : (
              <div className="mt-2 space-y-2">
                {evidence.signals.map((sig) => (
                  <div
                    key={sig.signal_id}
                    className="rounded border border-slate-800 bg-slate-950/60 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-slate-100">
                        {sig.signal_type}
                      </span>
                      <StatusBadge value={sig.severity} />
                    </div>
                    <div className="mt-1 text-[11px] text-slate-400">
                      {sig.signal_id} · {sig.agent_id} · Confidence{" "}
                      {(sig.confidence * 100).toFixed(0)}%
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
