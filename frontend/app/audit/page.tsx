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
import { fetchAudits } from "@/lib/api";
import { LOCAL_FIXTURE_SNAPSHOT } from "@/lib/fixtures";
import { formatUtcTimestamp } from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";
import type { ApiListResponse, AuditRecord } from "@/types/contracts";

const OFFLINE_FALLBACK: ApiListResponse<AuditRecord> = {
  items: LOCAL_FIXTURE_SNAPSHOT.audits,
  total: LOCAL_FIXTURE_SNAPSHOT.audits.length,
  source: "frontend_local_fixture",
  api_version: "v1",
};

export default function DecisionAuditPlaceholderPage() {
  const loadAudits = useCallback(() => fetchAudits(), []);
  const { state, retry, useOfflineSnapshot } = useApiResource(
    loadAudits,
    OFFLINE_FALLBACK
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Decision Audit"
        description="Read-only Phase 1 contract preview of decision provenance and score component traces."
        badgeText="Placeholder · Phase 1"
        badgeTone="warning"
      />

      <PhaseNoticeBanner
        title="Audit Explainability Explorer Deferred to Phase 2"
        description="This placeholder renders fixture decision traces matching the frozen Audit contract (`GET /api/v1/audits`). Rule diffing, counterfactual replay, and exportable compliance reports will be built in Phase 2."
        deferredItems={[
          "Rule version comparison",
          "Audit trace search & export",
          "Score attribution charts",
        ]}
      />

      {state.status === "loading" ? (
        <LoadingState label="Loading decision audit fixtures..." rows={3} />
      ) : state.status === "error" ? (
        <ErrorState
          title="Unable to load audit traces from backend"
          message={state.message}
          onRetry={() => void retry()}
          onUseLocalFixtures={useOfflineSnapshot}
        />
      ) : state.data.items.length === 0 ? (
        <EmptyState
          title="No decision audit fixtures found"
          description="Run `python -m app.seed` in backend/ to populate sample Audit records."
        />
      ) : (
        <div className="space-y-4">
          {state.data.items.map((audit) => (
            <article
              key={audit.trace_id}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-4">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="font-mono text-sm font-semibold text-cyan-300">
                    {audit.trace_id}
                  </span>
                  <StatusBadge value={audit.recommendation} />
                  <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300">
                    {audit.rule_version}
                  </span>
                </div>
                <span className="font-mono text-xs text-slate-400">
                  {formatUtcTimestamp(audit.created_at)}
                </span>
              </div>

              <div className="mt-4 grid gap-4 md:grid-cols-3">
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Linked Events & Signals
                  </div>
                  <div className="mt-2 space-y-1.5 text-xs">
                    <div>
                      <span className="text-slate-400">Events: </span>
                      <span className="font-mono text-slate-200">
                        {audit.event_ids.join(", ")}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-400">Signals: </span>
                      <span className="font-mono text-slate-200">
                        {audit.signal_ids.join(", ")}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Score Components
                  </div>
                  <dl className="mt-2 space-y-1 text-xs">
                    {Object.entries(audit.score_components).map(
                      ([component, value]) => (
                        <div
                          key={component}
                          className="flex items-center justify-between gap-2"
                        >
                          <dt className="font-mono text-slate-300">
                            {component}
                          </dt>
                          <dd className="font-mono font-semibold text-cyan-300">
                            +{value.toFixed(1)}
                          </dd>
                        </div>
                      )
                    )}
                  </dl>
                </div>

                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Memory References ({audit.memory_refs.length})
                  </div>
                  <ul className="mt-2 space-y-2 text-xs">
                    {audit.memory_refs.map((ref) => (
                      <li key={ref.memory_id}>
                        <div className="font-mono text-[11px] text-violet-300">
                          {ref.namespace} · {ref.memory_id}
                        </div>
                        <p className="text-slate-400">{ref.summary}</p>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
