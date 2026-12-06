import { useQuery } from "@tanstack/react-query";
import { FileSearch, Lock, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  CopyableId,
  EmptyState,
  ErrorState,
  LoadingState,
  StatCard,
} from "@/components/common/StatePanels";
import { StatusBadge } from "@/components/common/StatusBadge";
import { listAudits } from "@/features/decision-audit/api";
import { RECOMMENDED_ACTIONS } from "@/lib/constants";
import { formatUtcTimestamp } from "@/lib/formatters";
import type { RecommendedAction } from "@/types/contracts";

const PAGE_SIZE = 20;

export function AuditListPage() {
  const [traceSearch, setTraceSearch] = useState("");
  const [ruleVersionFilter, setRuleVersionFilter] = useState("");
  const [recommendationFilter, setRecommendationFilter] = useState<
    RecommendedAction | ""
  >("");
  const [createdFrom, setCreatedFrom] = useState("");
  const [createdTo, setCreatedTo] = useState("");
  const [offset, setOffset] = useState(0);

  const query = useQuery({
    queryKey: [
      "audits",
      {
        ruleVersionFilter,
        recommendationFilter,
        createdFrom,
        createdTo,
        offset,
      },
    ],
    queryFn: ({ signal }) =>
      listAudits(
        {
          ruleVersion: ruleVersionFilter || undefined,
          recommendation: recommendationFilter,
          createdFrom: createdFrom || undefined,
          createdTo: createdTo || undefined,
          limit: PAGE_SIZE,
          offset,
        },
        signal
      ),
  });

  const filteredItems = useMemo(() => {
    const items = query.data?.items ?? [];
    const term = traceSearch.trim().toLowerCase();
    if (!term) return items;
    return items.filter((a) => a.trace_id.toLowerCase().includes(term));
  }, [query.data?.items, traceSearch]);

  const total = query.data?.total ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900/70 px-4 py-3 text-xs text-slate-300">
        <div className="flex items-center gap-2">
          <Lock className="h-4 w-4 text-emerald-300" />
          <span>
            Decision Audit records are{" "}
            <strong className="text-slate-100">append-only & immutable</strong>.
            Edit and delete operations are intentionally disabled.
          </span>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard
          label="Filtered Audit Traces"
          value={query.isLoading ? "..." : String(total)}
        />
        <StatCard
          label="Displayed Page"
          value={query.isLoading ? "..." : String(filteredItems.length)}
          tone="blue"
        />
        <StatCard
          label="Memory-Linked (Page)"
          value={
            query.isLoading
              ? "..."
              : String(
                  filteredItems.filter((a) => a.memory_refs.length > 0).length
                )
          }
          tone="emerald"
        />
      </div>

      {/* Filters */}
      <section
        aria-label="Audit Filters"
        className="rounded-lg border border-slate-800 bg-slate-900/70 p-4"
      >
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-5">
          <div>
            <label
              htmlFor="audit-search"
              className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
            >
              Trace ID (Page)
            </label>
            <div className="relative mt-1">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
              <input
                id="audit-search"
                type="text"
                value={traceSearch}
                onChange={(e) => setTraceSearch(e.target.value)}
                placeholder="trace_..."
                className="w-full rounded border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2.5 text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="audit-rule-version"
              className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
            >
              Rule Version
            </label>
            <input
              id="audit-rule-version"
              type="text"
              value={ruleVersionFilter}
              onChange={(e) => {
                setRuleVersionFilter(e.target.value);
                setOffset(0);
              }}
              placeholder="e.g. dev2-audit-v1.0"
              className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="audit-recommendation"
              className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
            >
              Recommendation
            </label>
            <select
              id="audit-recommendation"
              value={recommendationFilter}
              onChange={(e) => {
                setRecommendationFilter(
                  e.target.value as RecommendedAction | ""
                );
                setOffset(0);
              }}
              className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="">All actions</option>
              {RECOMMENDED_ACTIONS.map((act) => (
                <option key={act} value={act}>
                  {act}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="audit-from"
              className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
            >
              Created From (UTC Z)
            </label>
            <input
              id="audit-from"
              type="text"
              value={createdFrom}
              onChange={(e) => {
                setCreatedFrom(e.target.value);
                setOffset(0);
              }}
              placeholder="2026-12-01T00:00:00Z"
              className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="audit-to"
              className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
            >
              Created To (UTC Z)
            </label>
            <input
              id="audit-to"
              type="text"
              value={createdTo}
              onChange={(e) => {
                setCreatedTo(e.target.value);
                setOffset(0);
              }}
              placeholder="2026-12-31T23:59:59Z"
              className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>
      </section>

      {query.isLoading ? (
        <LoadingState label="Loading decision audit traces..." rows={5} />
      ) : query.isError ? (
        <ErrorState
          title="Unable to load decision audits"
          message={
            query.error instanceof Error
              ? query.error.message
              : "Request failed."
          }
          onRetry={() => void query.refetch()}
        />
      ) : filteredItems.length === 0 ? (
        <EmptyState
          title="No decision audit traces found"
          description="No immutable decision audit records matched the current query."
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900/70">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-slate-900 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  <th className="px-4 py-3">Trace ID</th>
                  <th className="px-4 py-3">Rule Version</th>
                  <th className="px-4 py-3">Recommendation</th>
                  <th className="px-4 py-3">Events / Signals</th>
                  <th className="px-4 py-3">Memory Refs</th>
                  <th className="px-4 py-3">Score Components</th>
                  <th className="px-4 py-3">Created At (UTC)</th>
                  <th className="px-4 py-3 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {filteredItems.map((audit) => (
                  <tr
                    key={audit.trace_id}
                    className="transition hover:bg-slate-800/40"
                  >
                    <td className="px-4 py-3">
                      <CopyableId value={audit.trace_id} maxLen={22} />
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-200">
                      {audit.rule_version}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={audit.recommendation} />
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">
                      {audit.event_ids.length} evt / {audit.signal_ids.length}{" "}
                      sig
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">
                      {audit.memory_refs.length}
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">
                      {Object.keys(audit.score_components).length} rules
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-400">
                      {formatUtcTimestamp(audit.created_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/audit/${encodeURIComponent(audit.trace_id)}`}
                        className="inline-flex items-center gap-1 rounded border border-blue-500/35 bg-blue-500/10 px-2.5 py-1 text-xs font-medium text-blue-200 transition hover:bg-blue-500/20"
                      >
                        <FileSearch className="h-3.5 w-3.5" />
                        Trace
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between border-t border-slate-800 bg-slate-900/90 px-4 py-2.5 text-xs text-slate-400">
            <span>
              Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of{" "}
              {total} total
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
                className="rounded border border-slate-700 px-2.5 py-1 text-slate-200 disabled:cursor-not-allowed disabled:opacity-40 hover:bg-slate-800"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
                className="rounded border border-slate-700 px-2.5 py-1 text-slate-200 disabled:cursor-not-allowed disabled:opacity-40 hover:bg-slate-800"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
