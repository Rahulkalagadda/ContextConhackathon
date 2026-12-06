import { useQuery } from "@tanstack/react-query";
import { ArrowUpDown, Search, ShieldAlert } from "lucide-react";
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
import { listInvestigations } from "@/features/investigations/api";
import { INVESTIGATION_STATUSES, RISK_BANDS } from "@/lib/constants";
import type { InvestigationStatus, RiskBand } from "@/types/contracts";

const PAGE_SIZE = 20;

export function InvestigationListPage() {
  const [searchText, setSearchText] = useState("");
  const [accountFilter, setAccountFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<InvestigationStatus | "">("");
  const [riskBandFilter, setRiskBandFilter] = useState<RiskBand | "">("");
  const [sortBy, setSortBy] = useState<"risk_desc" | "risk_asc" | "id_asc">(
    "risk_desc"
  );
  const [offset, setOffset] = useState(0);

  const query = useQuery({
    queryKey: [
      "investigations",
      { accountFilter, statusFilter, riskBandFilter, offset },
    ],
    queryFn: ({ signal }) =>
      listInvestigations(
        {
          accountId: accountFilter || undefined,
          status: statusFilter,
          riskBand: riskBandFilter,
          limit: PAGE_SIZE,
          offset,
        },
        signal
      ),
  });

  const filteredAndSorted = useMemo(() => {
    const items = query.data?.items ?? [];
    const term = searchText.trim().toLowerCase();
    const searched = term
      ? items.filter(
          (inv) =>
            inv.investigation_id.toLowerCase().includes(term) ||
            inv.account_id.toLowerCase().includes(term)
        )
      : items;

    return [...searched].sort((a, b) => {
      if (sortBy === "risk_desc") return b.risk_score - a.risk_score;
      if (sortBy === "risk_asc") return a.risk_score - b.risk_score;
      return a.investigation_id.localeCompare(b.investigation_id);
    });
  }, [query.data?.items, searchText, sortBy]);

  const total = query.data?.total ?? 0;
  const pageItems = query.data?.items ?? [];
  const criticalCount = pageItems.filter(
    (i) => i.risk_band === "critical"
  ).length;
  const escalatedCount = pageItems.filter(
    (i) => i.status === "escalated"
  ).length;

  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Filtered Investigations"
          value={query.isLoading ? "..." : String(total)}
          hint="Persisted in Developer 2 SQLite"
        />
        <StatCard
          label="Displayed Page"
          value={query.isLoading ? "..." : String(filteredAndSorted.length)}
          hint={`Limit ${PAGE_SIZE} · Offset ${offset}`}
          tone="blue"
        />
        <StatCard
          label="Critical Band (Page)"
          value={query.isLoading ? "..." : String(criticalCount)}
          tone={criticalCount > 0 ? "rose" : "default"}
        />
        <StatCard
          label="Escalated (Page)"
          value={query.isLoading ? "..." : String(escalatedCount)}
          tone={escalatedCount > 0 ? "amber" : "default"}
        />
      </div>

      {/* Filters & Search Bar */}
      <section
        aria-label="Investigation Filters"
        className="rounded-lg border border-slate-800 bg-slate-900/70 p-4"
      >
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-5">
          <div>
            <label
              htmlFor="inv-search"
              className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
            >
              Search (Current Page)
            </label>
            <div className="relative mt-1">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
              <input
                id="inv-search"
                type="text"
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                placeholder="inv_... or acct_..."
                className="w-full rounded border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2.5 text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="inv-account-filter"
              className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
            >
              Account ID (Server)
            </label>
            <input
              id="inv-account-filter"
              type="text"
              value={accountFilter}
              onChange={(e) => {
                setAccountFilter(e.target.value);
                setOffset(0);
              }}
              placeholder="Exact account_id"
              className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="inv-band-filter"
              className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
            >
              Risk Band
            </label>
            <select
              id="inv-band-filter"
              value={riskBandFilter}
              onChange={(e) => {
                setRiskBandFilter(e.target.value as RiskBand | "");
                setOffset(0);
              }}
              className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="">All risk bands</option>
              {RISK_BANDS.map((band) => (
                <option key={band} value={band}>
                  {band}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="inv-status-filter"
              className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
            >
              Status
            </label>
            <select
              id="inv-status-filter"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as InvestigationStatus | "");
                setOffset(0);
              }}
              className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="">All statuses</option>
              {INVESTIGATION_STATUSES.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="inv-sort"
              className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
            >
              Sort Order
            </label>
            <div className="relative mt-1">
              <ArrowUpDown className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
              <select
                id="inv-sort"
                value={sortBy}
                onChange={(e) =>
                  setSortBy(
                    e.target.value as "risk_desc" | "risk_asc" | "id_asc"
                  )
                }
                className="w-full rounded border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2.5 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
              >
                <option value="risk_desc">Risk Score (High → Low)</option>
                <option value="risk_asc">Risk Score (Low → High)</option>
                <option value="id_asc">Investigation ID (A → Z)</option>
              </select>
            </div>
          </div>
        </div>
      </section>

      {/* Results Table */}
      {query.isLoading ? (
        <LoadingState label="Loading investigations from port 8002..." rows={5} />
      ) : query.isError ? (
        <ErrorState
          title="Unable to load investigations"
          message={
            query.error instanceof Error
              ? query.error.message
              : "Unexpected error reaching /api/v1/investigations"
          }
          onRetry={() => void query.refetch()}
        />
      ) : filteredAndSorted.length === 0 ? (
        <EmptyState
          title="No investigations match the current criteria"
          description="No investigation records were returned by the backend for the active filters. Create investigations via the API or adjust your filters."
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900/70">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-slate-900 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  <th className="px-4 py-3">Investigation ID</th>
                  <th className="px-4 py-3">Account ID</th>
                  <th className="px-4 py-3">Risk Score</th>
                  <th className="px-4 py-3">Risk Band</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Recommendation</th>
                  <th className="px-4 py-3">Timeline</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {filteredAndSorted.map((inv) => (
                  <tr
                    key={inv.investigation_id}
                    className="transition hover:bg-slate-800/40"
                  >
                    <td className="px-4 py-3">
                      <CopyableId value={inv.investigation_id} maxLen={22} />
                    </td>
                    <td className="px-4 py-3">
                      <CopyableId value={inv.account_id} maxLen={20} />
                    </td>
                    <td className="px-4 py-3 font-mono font-semibold text-slate-100">
                      {inv.risk_score.toFixed(1)}
                      <span className="text-slate-500"> / 100</span>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={inv.risk_band} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={inv.status} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={inv.recommendation} />
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">
                      {inv.timeline.length} entries
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/investigations/${encodeURIComponent(
                          inv.investigation_id
                        )}`}
                        className="inline-flex items-center gap-1 rounded border border-blue-500/35 bg-blue-500/10 px-2.5 py-1 text-xs font-medium text-blue-200 transition hover:bg-blue-500/20"
                      >
                        <ShieldAlert className="h-3.5 w-3.5" />
                        Inspect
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
