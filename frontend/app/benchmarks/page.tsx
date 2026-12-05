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
import { fetchBenchmarks } from "@/lib/api";
import { LOCAL_FIXTURE_SNAPSHOT } from "@/lib/fixtures";
import { useApiResource } from "@/lib/useApiResource";
import type { ApiListResponse, BenchmarkRecord } from "@/types/contracts";

const OFFLINE_FALLBACK: ApiListResponse<BenchmarkRecord> = {
  items: LOCAL_FIXTURE_SNAPSHOT.benchmarks,
  total: LOCAL_FIXTURE_SNAPSHOT.benchmarks.length,
  source: "frontend_local_fixture",
  api_version: "v1",
};

export default function BenchmarkLabPlaceholderPage() {
  const loadBenchmarks = useCallback(() => fetchBenchmarks(), []);
  const { state, retry, useOfflineSnapshot } = useApiResource(
    loadBenchmarks,
    OFFLINE_FALLBACK
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Benchmark Lab"
        description="Read-only Phase 1 contract preview comparing `no_memory` vs `shared_memory` fixture runs."
        badgeText="Placeholder · Phase 1"
        badgeTone="warning"
      />

      <PhaseNoticeBanner
        title="Automated Benchmark Runner Deferred to Phase 2"
        description="This placeholder renders fixture run summaries matching the frozen Benchmark contract (`GET /api/v1/benchmarks`). Scenario execution, live progress streaming, and side-by-side Meko ablation charts will be implemented in Phase 2."
        deferredItems={[
          "Synthetic ATO scenario replay runner",
          "no_memory vs shared_memory delta charts",
          "Generated HTML/JSON benchmark report hosting",
        ]}
      />

      {state.status === "loading" ? (
        <LoadingState label="Loading benchmark run fixtures..." rows={3} />
      ) : state.status === "error" ? (
        <ErrorState
          title="Unable to load benchmarks from backend"
          message={state.message}
          onRetry={() => void retry()}
          onUseLocalFixtures={useOfflineSnapshot}
        />
      ) : state.data.items.length === 0 ? (
        <EmptyState
          title="No benchmark fixtures found"
          description="Run `python -m app.seed` in backend/ to populate sample Benchmark records."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {state.data.items.map((run) => (
            <article
              key={run.run_id}
              className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/70 p-5"
            >
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-sm font-semibold text-cyan-300">
                    {run.run_id}
                  </span>
                  <StatusBadge value={run.status} />
                </div>

                <div className="mt-2.5 flex items-center gap-2">
                  <StatusBadge value={run.mode} />
                  <span className="font-mono text-xs text-slate-400">
                    Progress: {run.progress.toFixed(0)}%
                  </span>
                </div>

                <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="h-full rounded-full bg-cyan-400 transition-all"
                    style={{
                      width: `${Math.max(0, Math.min(100, run.progress))}%`,
                    }}
                  />
                </div>

                <dl className="mt-4 space-y-1.5 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
                  {Object.entries(run.metrics).map(([metricKey, metricVal]) => (
                    <div
                      key={metricKey}
                      className="flex items-center justify-between gap-2"
                    >
                      <dt className="font-mono text-slate-400">{metricKey}</dt>
                      <dd className="font-mono font-medium text-slate-100">
                        {String(metricVal)}
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>

              <div className="mt-4 border-t border-slate-800/80 pt-3 text-[11px] text-slate-400">
                Report URL:{" "}
                <span className="font-mono text-slate-300">
                  {run.report_url ?? "null (not generated)"}
                </span>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
