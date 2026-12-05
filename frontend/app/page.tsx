"use client";

import Link from "next/link";
import {
  Activity,
  ArrowRight,
  Radio,
  Server,
  ShieldAlert,
} from "lucide-react";
import { useCallback, useMemo } from "react";
import { PageHeader } from "@/components/PageHeader";
import { PhaseNoticeBanner } from "@/components/PhaseNoticeBanner";
import { StatCard } from "@/components/StatCard";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/StatePanels";
import { StatusBadge } from "@/components/StatusBadge";
import {
  fetchEvents,
  fetchHealth,
  fetchInvestigations,
  fetchSignals,
} from "@/lib/api";
import { APP_CONFIG } from "@/lib/config";
import { LOCAL_FIXTURE_SNAPSHOT } from "@/lib/fixtures";
import { formatLabel, formatUtcTimestamp } from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";
import type {
  EventRecord,
  HealthResponse,
  InvestigationRecord,
  SignalRecord,
} from "@/types/contracts";

interface DashboardSnapshot {
  health: HealthResponse | null;
  events: EventRecord[];
  signals: SignalRecord[];
  investigations: InvestigationRecord[];
}

interface ActivityFeedItem {
  id: string;
  kind: "event" | "signal";
  account_id: string;
  title: string;
  detail: string;
  badge: string;
  timestamp: string;
}

const OFFLINE_DASHBOARD_FALLBACK: DashboardSnapshot = {
  health: null,
  events: LOCAL_FIXTURE_SNAPSHOT.events,
  signals: LOCAL_FIXTURE_SNAPSHOT.signals,
  investigations: LOCAL_FIXTURE_SNAPSHOT.investigations,
};

export default function CommandCentrePage() {
  const fetchDashboard = useCallback(async (): Promise<DashboardSnapshot> => {
    const [health, eventsRes, signalsRes, investigationsRes] = await Promise.all([
      fetchHealth(),
      fetchEvents(),
      fetchSignals(),
      fetchInvestigations(),
    ]);
    return {
      health,
      events: eventsRes.items,
      signals: signalsRes.items,
      investigations: investigationsRes.items,
    };
  }, []);

  const { state, retry, useOfflineSnapshot } = useApiResource(
    fetchDashboard,
    OFFLINE_DASHBOARD_FALLBACK
  );

  const activityFeed = useMemo<ActivityFeedItem[]>(() => {
    if (state.status !== "ready") {
      return [];
    }
    const eventItems: ActivityFeedItem[] = state.data.events.map((evt) => ({
      id: evt.event_id,
      kind: "event",
      account_id: evt.account_id,
      title: formatLabel(evt.event_type),
      detail: `Channel: ${formatLabel(evt.channel)}${evt.ip_address ? ` · IP: ${evt.ip_address}` : ""}`,
      badge: evt.event_type,
      timestamp: evt.event_timestamp,
    }));

    const signalItems: ActivityFeedItem[] = state.data.signals.map((sig) => ({
      id: sig.signal_id,
      kind: "signal",
      account_id: sig.account_id,
      title: sig.signal_type,
      detail: `${formatLabel(sig.agent_id)} · Confidence ${Math.round(sig.confidence * 100)}%`,
      badge: sig.severity,
      timestamp: sig.observed_at,
    }));

    return [...eventItems, ...signalItems].sort(
      (a, b) =>
        new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime()
    );
  }, [state]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Command Centre"
        description="Phase 1 SentinelX telemetry shell backed by frozen contracts and local SQLite fixtures."
        badgeText="Phase 1 · Fixture Telemetry"
        badgeTone="info"
      />

      <PhaseNoticeBanner
        title="Foundation Environment Active"
        description="Metrics and feed entries below come from seeded synthetic fixture records so Developer 1 and Developer 2 can build and integrate independently. Live scoring, correlation, and Meko memory remain deferred to Phase 2."
        deferredItems={[
          "Real-time agent inference",
          "Cross-signal correlation engine",
          "Meko shared memory sync",
        ]}
      />

      {state.status === "loading" ? (
        <LoadingState label="Fetching Command Centre fixture metrics..." rows={4} />
      ) : state.status === "error" ? (
        <ErrorState
          title="Command Centre could not load live fixture APIs"
          message={state.message}
          onRetry={() => void retry()}
          onUseLocalFixtures={useOfflineSnapshot}
        />
      ) : (
        <>
          {state.usingOfflineSnapshot ? (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
              Showing in-browser local fixture snapshot because the FastAPI
              backend is offline. Start the backend on port 8001 and refresh to
              read SQLite fixture records.
            </div>
          ) : null}

          {/* Summary KPI Grid */}
          <section
            aria-label="Key Telemetry Counters"
            className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
          >
            <StatCard
              label="Total Events"
              value={state.data.events.length}
              subtitle="Seeded synthetic telemetry events"
              icon={<Activity className="h-5 w-5" />}
              accentClass="text-cyan-400"
            />
            <StatCard
              label="Total Signals"
              value={state.data.signals.length}
              subtitle="Fixture signals across 4 agent domains"
              icon={<Radio className="h-5 w-5" />}
              accentClass="text-violet-400"
            />
            <StatCard
              label="Active Investigations"
              value={
                state.data.investigations.filter(
                  (inv) =>
                    inv.status === "open" ||
                    inv.status === "monitoring" ||
                    inv.status === "escalated"
                ).length
              }
              subtitle={`${state.data.investigations.length} total fixture investigations`}
              icon={<ShieldAlert className="h-5 w-5" />}
              accentClass="text-amber-400"
            />
            <StatCard
              label="Backend Connection"
              value={state.data.health ? "Connected" : "Offline Snapshot"}
              subtitle={
                state.data.health
                  ? `${state.data.health.database.driver} (${state.data.health.database.status}) · v${state.data.health.version}`
                  : `Target: ${APP_CONFIG.apiBaseUrl}`
              }
              icon={<Server className="h-5 w-5" />}
              accentClass={
                state.data.health ? "text-emerald-400" : "text-rose-400"
              }
            />
          </section>

          {/* Activity Feed + Quick Navigation */}
          <div className="grid gap-6 lg:grid-cols-3">
            <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-2">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-slate-100">
                    Recent Activity Feed
                  </h2>
                  <p className="text-xs text-slate-400">
                    Chronological synthetic events and fixture agent signals
                  </p>
                </div>
                <StatusBadge
                  value={
                    state.usingOfflineSnapshot
                      ? "Offline Snapshot"
                      : "SQLite Fixture Store"
                  }
                  tone={state.usingOfflineSnapshot ? "warning" : "success"}
                  raw
                />
              </div>

              {activityFeed.length === 0 ? (
                <EmptyState
                  title="No fixture activity recorded"
                  description="Run `python -m app.seed` in backend/ to populate local SQLite fixture events and signals."
                />
              ) : (
                <ul className="divide-y divide-slate-800/80">
                  {activityFeed.map((item) => (
                    <li
                      key={`${item.kind}-${item.id}`}
                      className="flex flex-col gap-2 py-3.5 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded border border-slate-700 bg-slate-800 px-1.5 py-0.5 font-mono text-[11px] uppercase text-slate-300">
                            {item.kind}
                          </span>
                          <span className="font-mono text-xs text-cyan-300">
                            {item.id}
                          </span>
                          <span className="text-sm font-medium text-slate-100">
                            {item.title}
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-slate-400">
                          Account{" "}
                          <span className="font-mono text-slate-300">
                            {item.account_id}
                          </span>{" "}
                          · {item.detail}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-2.5 sm:flex-col sm:items-end sm:gap-1">
                        <StatusBadge value={item.badge} />
                        <span className="font-mono text-[11px] text-slate-500">
                          {formatUtcTimestamp(item.timestamp)}
                        </span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* Module Directory */}
            <aside className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
              <h2 className="text-base font-semibold text-slate-100">
                Workspace Modules
              </h2>
              <p className="mt-1 text-xs text-slate-400">
                Navigate across Phase 1 shell pages and contract views.
              </p>
              <div className="mt-4 space-y-2.5">
                {[
                  {
                    href: "/agents",
                    title: "Agent Intelligence",
                    subtitle: "4 domain agent placeholder cards",
                  },
                  {
                    href: "/memory",
                    title: "Memory Explorer",
                    subtitle:
                      "Raw Signals & Confirmed Patterns fixture categories",
                  },
                  {
                    href: "/investigations",
                    title: "Investigation Workspace",
                    subtitle: "Fixture investigation preview (Phase 2 UI)",
                  },
                  {
                    href: "/audit",
                    title: "Decision Audit",
                    subtitle: "Trace & score component contract preview",
                  },
                  {
                    href: "/benchmarks",
                    title: "Benchmark Lab",
                    subtitle: "no_memory vs shared_memory fixture preview",
                  },
                ].map((link) => (
                  <Link
                    key={link.href}
                    href={link.href}
                    className="group flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 p-3 transition hover:border-cyan-500/40 hover:bg-slate-900"
                  >
                    <div>
                      <div className="text-sm font-medium text-slate-100 group-hover:text-cyan-200">
                        {link.title}
                      </div>
                      <div className="text-xs text-slate-400">
                        {link.subtitle}
                      </div>
                    </div>
                    <ArrowRight className="h-4 w-4 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-cyan-300" />
                  </Link>
                ))}
              </div>
            </aside>
          </div>
        </>
      )}
    </div>
  );
}
