"use client";

import { Database, Layers } from "lucide-react";
import { useCallback } from "react";
import { PageHeader } from "@/components/PageHeader";
import { PhaseNoticeBanner } from "@/components/PhaseNoticeBanner";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/StatePanels";
import { StatusBadge } from "@/components/StatusBadge";
import { fetchMemoryFixtures } from "@/lib/api";
import { LOCAL_MEMORY_FIXTURES } from "@/lib/fixtures";
import { formatUtcTimestamp } from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";

export default function MemoryExplorerPage() {
  const loadMemory = useCallback(() => fetchMemoryFixtures(), []);
  const { state, retry, useOfflineSnapshot } = useApiResource(
    loadMemory,
    LOCAL_MEMORY_FIXTURES
  );

  const activeData =
    state.status === "ready" ? state.data : LOCAL_MEMORY_FIXTURES;
  const rawSignals = activeData.categories["SentinelX-Raw-Signals"] ?? [];
  const confirmedPatterns =
    activeData.categories["SentinelX-Confirmed-Patterns"] ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Memory Explorer"
        description="Inspect the two SentinelX shared-memory namespaces using Phase 1 fixture data."
        badgeText="Fixture Mode · Meko Deferred"
        badgeTone="accent"
      />

      <PhaseNoticeBanner
        title="Meko Shared Memory Integration Deferred to Phase 2"
        description="In Phase 1, both memory categories render static synthetic fixtures without requiring Meko credentials or live vector/memory services. Actual memory writes, semantic retrieval, and pattern promotion will be integrated in Phase 2."
        deferredItems={[
          "Meko SDK/API client integration",
          "Automated signal-to-pattern promotion",
          "Cross-agent semantic query latency tracking",
        ]}
      />

      {state.status === "loading" ? (
        <LoadingState label="Loading memory namespace fixtures..." rows={3} />
      ) : state.status === "error" ? (
        <ErrorState
          title="Could not sync memory fixtures from backend"
          message={state.message}
          onRetry={() => void retry()}
          onUseLocalFixtures={useOfflineSnapshot}
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Category 1: SentinelX-Raw-Signals */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
            <div className="mb-4 flex items-start justify-between gap-3 border-b border-slate-800 pb-4">
              <div className="flex items-center gap-2.5">
                <Database className="h-5 w-5 text-cyan-400" />
                <div>
                  <h2 className="font-mono text-sm font-semibold text-slate-100">
                    SentinelX-Raw-Signals
                  </h2>
                  <p className="text-xs text-slate-400">
                    Short-term raw observations emitted by individual domain
                    agents
                  </p>
                </div>
              </div>
              <StatusBadge
                value={`${rawSignals.length} fixture entries`}
                tone="info"
                raw
              />
            </div>

            {rawSignals.length === 0 ? (
              <EmptyState
                title="No raw signal memory fixtures"
                description="No fixture items are configured for SentinelX-Raw-Signals."
              />
            ) : (
              <div className="space-y-3">
                {rawSignals.map((entry) => (
                  <article
                    key={entry.memory_id}
                    className="rounded-lg border border-slate-800 bg-slate-950/60 p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-xs font-medium text-cyan-300">
                        {entry.memory_id}
                      </span>
                      <span className="font-mono text-[11px] text-slate-500">
                        {formatUtcTimestamp(entry.recorded_at)}
                      </span>
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-slate-200">
                      {entry.summary}
                    </p>
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                      <span>
                        Account:{" "}
                        <code className="text-slate-200">
                          {entry.account_id}
                        </code>
                      </span>
                      <span>·</span>
                      <span>
                        Signal:{" "}
                        <code className="text-slate-200">
                          {entry.source_signal_id}
                        </code>
                      </span>
                    </div>
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {entry.tags.map((tag) => (
                        <span
                          key={tag}
                          className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300"
                        >
                          #{tag}
                        </span>
                      ))}
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>

          {/* Category 2: SentinelX-Confirmed-Patterns */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
            <div className="mb-4 flex items-start justify-between gap-3 border-b border-slate-800 pb-4">
              <div className="flex items-center gap-2.5">
                <Layers className="h-5 w-5 text-violet-400" />
                <div>
                  <h2 className="font-mono text-sm font-semibold text-slate-100">
                    SentinelX-Confirmed-Patterns
                  </h2>
                  <p className="text-xs text-slate-400">
                    Validated multi-signal account-takeover patterns shared
                    across agents
                  </p>
                </div>
              </div>
              <StatusBadge
                value={`${confirmedPatterns.length} fixture patterns`}
                tone="accent"
                raw
              />
            </div>

            {confirmedPatterns.length === 0 ? (
              <EmptyState
                title="No confirmed pattern memory fixtures"
                description="No fixture items are configured for SentinelX-Confirmed-Patterns."
              />
            ) : (
              <div className="space-y-3">
                {confirmedPatterns.map((pattern) => (
                  <article
                    key={pattern.memory_id}
                    className="rounded-lg border border-slate-800 bg-slate-950/60 p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-xs font-medium text-violet-300">
                        {pattern.memory_id}
                      </span>
                      <StatusBadge
                        value={`Weight ${Math.round(pattern.confidence_weight * 100)}%`}
                        tone="accent"
                        raw
                      />
                    </div>
                    <h3 className="mt-2 text-sm font-semibold text-slate-100">
                      {pattern.title}
                    </h3>
                    <p className="mt-1 text-xs leading-relaxed text-slate-300">
                      {pattern.summary}
                    </p>
                    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                      <span className="font-mono text-slate-300">
                        {pattern.pattern_code}
                      </span>
                      <span className="font-mono text-slate-500">
                        Updated: {formatUtcTimestamp(pattern.updated_at)}
                      </span>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400">
                      <span>Supporting signals:</span>
                      {pattern.supporting_signal_ids.map((sigId) => (
                        <code
                          key={sigId}
                          className="rounded bg-slate-800 px-1.5 py-0.5 text-cyan-300"
                        >
                          {sigId}
                        </code>
                      ))}
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
