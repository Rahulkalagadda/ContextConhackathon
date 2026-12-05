"use client";

import { useCallback } from "react";
import { PageHeader } from "@/components/PageHeader";
import { PhaseNoticeBanner } from "@/components/PhaseNoticeBanner";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/StatePanels";
import { StatusBadge } from "@/components/StatusBadge";
import { fetchInvestigations } from "@/lib/api";
import { LOCAL_FIXTURE_SNAPSHOT } from "@/lib/fixtures";
import { formatUtcTimestamp } from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";
import type { ApiListResponse, InvestigationRecord } from "@/types/contracts";

const OFFLINE_FALLBACK: ApiListResponse<InvestigationRecord> = {
  items: LOCAL_FIXTURE_SNAPSHOT.investigations,
  total: LOCAL_FIXTURE_SNAPSHOT.investigations.length,
  source: "frontend_local_fixture",
  api_version: "v1",
};

export default function InvestigationsPlaceholderPage() {
  const loadInvestigations = useCallback(() => fetchInvestigations(), []);
  const { state, retry, useOfflineSnapshot } = useApiResource(
    loadInvestigations,
    OFFLINE_FALLBACK
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Investigation Workspace"
        description="Read-only Phase 1 contract preview of correlated account investigations."
        badgeText="Placeholder · Phase 1"
        badgeTone="warning"
      />

      <PhaseNoticeBanner
        title="Investigation Triage Workspace Deferred to Phase 2"
        description="This placeholder renders fixture records matching the frozen Investigation contract (`GET /api/v1/investigations`). Analyst triage actions, status transitions, and live correlation graphs will be added in Phase 2."
        deferredItems={[
          "Interactive analyst resolution workflow",
          "Account entity timeline graph",
          "Risk band drill-down",
        ]}
      />

      {state.status === "loading" ? (
        <LoadingState label="Loading investigation fixtures..." rows={3} />
      ) : state.status === "error" ? (
        <ErrorState
          title="Unable to load investigations from backend"
          message={state.message}
          onRetry={() => void retry()}
          onUseLocalFixtures={useOfflineSnapshot}
        />
      ) : state.data.items.length === 0 ? (
        <EmptyState
          title="No investigation fixtures found"
          description="Seed the SQLite store with `python -m app.seed` to populate sample investigation records."
        />
      ) : (
        <div className="space-y-4">
          {state.data.items.map((inv) => (
            <article
              key={inv.investigation_id}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-5"
            >
              <div className="flex flex-col gap-3 border-b border-slate-800/80 pb-4 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="font-mono text-sm font-semibold text-cyan-300">
                      {inv.investigation_id}
                    </span>
                    <StatusBadge value={inv.status} />
                    <StatusBadge value={inv.risk_band} />
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    Account:{" "}
                    <code className="text-slate-200">{inv.account_id}</code> ·
                    Recommended Action:{" "}
                    <span className="font-medium text-slate-200">
                      {inv.recommendation}
                    </span>
                  </p>
                </div>
                <div className="text-left sm:text-right">
                  <div className="text-[11px] uppercase tracking-wider text-slate-400">
                    Fixture Risk Score
                  </div>
                  <div className="text-2xl font-semibold text-slate-50">
                    {inv.risk_score.toFixed(1)}
                    <span className="text-xs text-slate-500"> / 100</span>
                  </div>
                </div>
              </div>

              <div className="mt-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Timeline Entries ({inv.timeline.length})
                </h3>
                <ul className="mt-2 space-y-2">
                  {inv.timeline.map((entry, idx) => (
                    <li
                      key={`${inv.investigation_id}-tl-${idx}`}
                      className="flex flex-col gap-1 rounded-lg border border-slate-800/80 bg-slate-950/60 px-3.5 py-2.5 text-xs sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div>
                        <span className="font-mono text-cyan-300">
                          {entry.actor}
                        </span>
                        <span className="mx-2 text-slate-600">·</span>
                        <span className="text-slate-200">
                          {entry.event_summary}
                        </span>
                      </div>
                      <span className="shrink-0 font-mono text-[11px] text-slate-500">
                        {formatUtcTimestamp(entry.timestamp)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
