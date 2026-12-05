"use client";

import Link from "next/link";
import {
  Activity,
  AlertOctagon,
  ArrowRight,
  Database,
  GitMerge,
  Play,
  Radio,
  ShieldCheck,
} from "lucide-react";
import { useCallback, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatCard } from "@/components/StatCard";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/StatePanels";
import { StatusBadge } from "@/components/StatusBadge";
import {
  analyzeCorrelation,
  analyzeDeviceEvents,
  analyzeLoginEvents,
  fetchHealth,
  fetchIntelligenceSummary,
  scoreRisk,
  verifyCandidate,
} from "@/lib/api";
import {
  LOCAL_INTELLIGENCE_FALLBACK,
  SYNTHETIC_DEMO_ATO_SCENARIO,
} from "@/lib/fixtures";
import {
  formatConfidencePercent,
  formatLabel,
  formatUtcTimestamp,
} from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";
import type { HealthResponse } from "@/types/contracts";
import type { IntelligenceSummaryResponse } from "@/types/intelligence";

interface CommandCentrePayload {
  summary: IntelligenceSummaryResponse;
  health: HealthResponse | null;
}

const OFFLINE_FALLBACK: CommandCentrePayload = {
  summary: LOCAL_INTELLIGENCE_FALLBACK,
  health: null,
};

export default function CommandCentrePage() {
  const [pipelineRunning, setPipelineRunning] = useState(false);
  const [pipelineFeedback, setPipelineFeedback] = useState<string | null>(null);

  const loadCommandCentre =
    useCallback(async (): Promise<CommandCentrePayload> => {
      const [summary, health] = await Promise.all([
        fetchIntelligenceSummary(),
        fetchHealth(),
      ]);
      return { summary, health };
    }, []);

  const { state, retry, useOfflineSnapshot } = useApiResource(
    loadCommandCentre,
    OFFLINE_FALLBACK
  );

  const handleRunSyntheticPipeline = async () => {
    setPipelineRunning(true);
    setPipelineFeedback(null);
    try {
      const loginRes = await analyzeLoginEvents({
        events: SYNTHETIC_DEMO_ATO_SCENARIO.events,
        history_events: SYNTHETIC_DEMO_ATO_SCENARIO.history_events,
        persist: true,
        write_to_raw_memory: true,
      });
      const deviceRes = await analyzeDeviceEvents({
        events: SYNTHETIC_DEMO_ATO_SCENARIO.events,
        history_events: SYNTHETIC_DEMO_ATO_SCENARIO.history_events,
        persist: true,
        write_to_raw_memory: true,
      });

      const allSignals = [
        ...loginRes.signals_generated,
        ...deviceRes.signals_generated,
      ];
      const signalIds = allSignals.map((sig) => sig.signal_id);

      let statusNote = `Analyzed ${SYNTHETIC_DEMO_ATO_SCENARIO.events.length} synthetic events (Login signals: ${loginRes.signals_generated.length}, Device signals: ${deviceRes.signals_generated.length}).`;

      if (signalIds.length > 0) {
        const corrRes = await analyzeCorrelation({
          signal_ids: signalIds,
          window_minutes: 60,
          persist: true,
        });
        const candidates = corrRes.result.candidates;
        if (candidates.length > 0) {
          const cand = candidates[0];
          const verifyRes = await verifyCandidate({
            correlation_id: cand.correlation_id,
            persist: true,
          });
          const riskRes = await scoreRisk({
            signal_ids: cand.source_signal_ids,
            correlation_id: cand.correlation_id,
            persist: true,
          });
          statusNote += ` Correlated ${cand.source_signal_ids.length} signals -> Verification: ${verifyRes.outcome} -> Risk Score: ${riskRes.risk_score} (${riskRes.risk_band}).`;
        }
      } else {
        statusNote +=
          " Synthetic scenario signals were already persisted in SQLite (deduplicated).";
      }

      setPipelineFeedback(statusNote);
      await retry();
    } catch (error) {
      setPipelineFeedback(
        error instanceof Error
          ? `Pipeline execution failed: ${error.message}`
          : "Pipeline execution failed."
      );
    } finally {
      setPipelineRunning(false);
    }
  };

  const riskDistributionEntries =
    state.status === "ready"
      ? (["critical", "high", "medium", "low"] as const).map((band) => ({
          band,
          count: state.data.summary.risk_distribution[band] ?? 0,
        }))
      : [];

  const totalRiskAssessments = riskDistributionEntries.reduce(
    (sum, item) => sum + item.count,
    0
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex-1">
          <PageHeader
            title="Command Centre"
            description="Developer 1 fraud-detection & collective-memory intelligence overview."
            badgeText="Phase 2 · Simulated & API-Backed"
            badgeTone="info"
          />
        </div>
        <button
          type="button"
          onClick={() => void handleRunSyntheticPipeline()}
          disabled={pipelineRunning || state.status !== "ready" || state.usingOfflineSnapshot}
          className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-4 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {pipelineRunning
            ? "Running Synthetic Pipeline..."
            : "Run Synthetic ATO Pipeline"}
        </button>
      </div>

      {/* Explicit Simulated Telemetry Notice */}
      <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 px-4 py-3 text-xs text-amber-200/90">
        <span className="font-semibold text-amber-300">
          Simulated / Mock Data Notice:
        </span>{" "}
        {state.status === "ready"
          ? state.data.summary.simulated_data_notice
          : "All telemetry displayed here uses synthetic demo scenarios and local collective memory. Transaction and Support agents belong to Developer 2."}
      </div>

      {pipelineFeedback ? (
        <div
          role="status"
          className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-3 text-xs text-cyan-100"
        >
          {pipelineFeedback}
        </div>
      ) : null}

      {state.status === "loading" ? (
        <LoadingState label="Loading Command Centre intelligence..." rows={4} />
      ) : state.status === "error" ? (
        <ErrorState
          title="Command Centre could not reach Developer 1 backend"
          message={state.message}
          onRetry={() => void retry()}
          onUseLocalFixtures={useOfflineSnapshot}
        />
      ) : (
        <>
          {state.usingOfflineSnapshot ? (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
              Showing deterministic offline fixture snapshot because the FastAPI
              backend on port 8001 is offline.
            </div>
          ) : null}

          {/* Core Intelligence KPIs */}
          <section
            aria-label="Intelligence Summary Metrics"
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5"
          >
            <StatCard
              label="Events Processed"
              value={state.data.summary.events_processed}
              subtitle="Simulated inbound telemetry events"
              icon={<Activity className="h-5 w-5" />}
              accentClass="text-cyan-400"
            />
            <StatCard
              label="Generated Signals"
              value={state.data.summary.generated_signals}
              subtitle="Provisional agent risk detections"
              icon={<Radio className="h-5 w-5" />}
              accentClass="text-violet-400"
            />
            <StatCard
              label="Correlated Groups"
              value={state.data.summary.correlated_candidates}
              subtitle={`${state.data.summary.active_investigations} active fixture investigations`}
              icon={<GitMerge className="h-5 w-5" />}
              accentClass="text-amber-400"
            />
            <StatCard
              label="Verified Patterns"
              value={state.data.summary.verified_patterns}
              subtitle="Confirmed patterns with provenance"
              icon={<ShieldCheck className="h-5 w-5" />}
              accentClass="text-emerald-400"
            />
            <StatCard
              label="Memory Provider"
              value={state.data.summary.memory_provider.provider.toUpperCase()}
              subtitle={
                state.data.health
                  ? `API Online · ${state.data.summary.memory_provider.status}`
                  : "Offline Snapshot"
              }
              icon={<Database className="h-5 w-5" />}
              accentClass="text-sky-400"
            />
          </section>

          {/* Risk Distribution + Backend / Memory Status */}
          <div className="grid gap-6 lg:grid-cols-3">
            <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-2">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-slate-100">
                    Current Risk Distribution & Deterministic Assessments
                  </h2>
                  <p className="text-xs text-slate-400">
                    Rule-versioned risk scores (0–100) with reason codes
                  </p>
                </div>
                <StatusBadge
                  value={`${state.data.summary.risk_assessments_count} assessments`}
                  tone="info"
                  raw
                />
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {riskDistributionEntries.map(({ band, count }) => {
                  const pct =
                    totalRiskAssessments > 0
                      ? Math.round((count / totalRiskAssessments) * 100)
                      : 0;
                  return (
                    <div
                      key={band}
                      className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"
                    >
                      <div className="flex items-center justify-between">
                        <StatusBadge value={band} />
                        <span className="font-mono text-lg font-semibold text-slate-100">
                          {count}
                        </span>
                      </div>
                      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                        <div
                          className={`h-full rounded-full ${
                            band === "critical" || band === "high"
                              ? "bg-rose-400"
                              : band === "medium"
                                ? "bg-amber-400"
                                : "bg-sky-400"
                          }`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <div className="mt-1 text-[11px] text-slate-500">
                        {pct}% of assessments
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Latest Risk Assessments */}
              {state.data.summary.latest_risk_assessments.length === 0 ? (
                <div className="mt-4">
                  <EmptyState
                    title="No risk assessments recorded yet"
                    description="Run the synthetic ATO pipeline above or POST to /api/v1/risk/score to evaluate deterministic risk."
                  />
                </div>
              ) : (
                <div className="mt-4 space-y-3">
                  {state.data.summary.latest_risk_assessments
                    .slice(0, 4)
                    .map((risk) => (
                      <div
                        key={risk.assessment_id}
                        className="rounded-lg border border-slate-800 bg-slate-950/70 p-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-xs font-semibold text-cyan-300">
                              {risk.assessment_id}
                            </span>
                            <StatusBadge value={risk.risk_band} />
                            <StatusBadge value={risk.recommendation} />
                            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300">
                              {risk.rule_version}
                            </span>
                          </div>
                          <div className="font-mono text-lg font-bold text-slate-50">
                            {risk.risk_score.toFixed(1)}
                            <span className="text-xs font-normal text-slate-500">
                              /100
                            </span>
                          </div>
                        </div>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {risk.reason_codes.map((code) => (
                            <span
                              key={code}
                              className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-200"
                            >
                              {code}
                            </span>
                          ))}
                        </div>
                      </div>
                    ))}
                </div>
              )}
            </section>

            {/* Backend & Collective Memory Health Card */}
            <aside className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <div>
                <h2 className="text-base font-semibold text-slate-100">
                  Platform & Memory Status
                </h2>
                <p className="mt-1 text-xs text-slate-400">
                  Adapter abstraction status (no Meko secrets required)
                </p>
              </div>

              <div className="space-y-2.5 rounded-lg border border-slate-800 bg-slate-950/60 p-3.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Active Provider</span>
                  <StatusBadge
                    value={state.data.summary.memory_provider.provider}
                  />
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Adapter Status</span>
                  <StatusBadge
                    value={state.data.summary.memory_provider.status}
                  />
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Database</span>
                  <span className="font-mono text-emerald-300">
                    {state.data.health
                      ? `${state.data.health.database.driver} (${state.data.health.database.status})`
                      : "offline"}
                  </span>
                </div>
                <p className="pt-1 text-[11px] leading-relaxed text-slate-400">
                  {state.data.summary.memory_provider.detail}
                </p>
              </div>

              <div className="space-y-2">
                <Link
                  href="/agents"
                  className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs font-medium text-slate-200 transition hover:border-cyan-500/40"
                >
                  <span>Inspect Login & Device Agents</span>
                  <ArrowRight className="h-4 w-4 text-cyan-400" />
                </Link>
                <Link
                  href="/memory"
                  className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs font-medium text-slate-200 transition hover:border-cyan-500/40"
                >
                  <span>Explore Raw & Confirmed Memory</span>
                  <ArrowRight className="h-4 w-4 text-cyan-400" />
                </Link>
              </div>
            </aside>
          </div>

          {/* Correlated Signal Groups + Verification Provenance */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-100">
                  Correlated Signal Groups & Verification Provenance
                </h2>
                <p className="text-xs text-slate-400">
                  Signals correlated across account, device, IP, and confirmed
                  pattern matches
                </p>
              </div>
              <StatusBadge
                value={`${state.data.summary.latest_correlations.length} candidate(s)`}
                tone="accent"
                raw
              />
            </div>

            {state.data.summary.latest_correlations.length === 0 ? (
              <EmptyState
                title="No correlated signal groups yet"
                description="Execute correlation analysis to group related signals across accounts, devices, and IPs."
              />
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {state.data.summary.latest_correlations.map((cand) => {
                  const matchingVerification =
                    state.data.summary.latest_verifications.find(
                      (v) => v.correlation_id === cand.correlation_id
                    );
                  return (
                    <article
                      key={cand.correlation_id}
                      className="rounded-lg border border-slate-800 bg-slate-950/60 p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono text-xs font-semibold text-cyan-300">
                          {cand.correlation_id}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <StatusBadge
                            value={
                              matchingVerification?.outcome ??
                              cand.verification_status
                            }
                          />
                          <span className="font-mono text-[11px] text-slate-400">
                            {formatConfidencePercent(
                              cand.correlation_confidence
                            )}{" "}
                            conf
                          </span>
                        </div>
                      </div>

                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {cand.correlation_dimensions.map((dim) => (
                          <span
                            key={dim}
                            className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300"
                          >
                            {dim}
                          </span>
                        ))}
                      </div>

                      <ul className="mt-2.5 space-y-1 text-xs text-slate-300">
                        {cand.correlation_reasons.map((reason, index) => (
                          <li key={`${cand.correlation_id}-reason-${index}`}>
                            • {reason}
                          </li>
                        ))}
                      </ul>

                      <div className="mt-3 border-t border-slate-800/80 pt-2.5 text-[11px] text-slate-400">
                        <div>
                          Source Signals:{" "}
                          <span className="font-mono text-slate-300">
                            {cand.source_signal_ids.join(", ")}
                          </span>
                        </div>
                        {matchingVerification ? (
                          <div className="mt-1">
                            Verification:{" "}
                            <span className="font-mono text-slate-300">
                              {matchingVerification.provenance.verification_method}
                            </span>{" "}
                            ·{" "}
                            <span className="font-mono text-emerald-300">
                              {matchingVerification.confirmed_pattern?.pattern_id ??
                                matchingVerification.reason_codes.join(", ")}
                            </span>
                          </div>
                        ) : null}
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>

          {/* Latest High-Risk Alerts & Recent Simulated Event Feed */}
          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AlertOctagon className="h-4 w-4 text-rose-400" />
                  <h2 className="text-base font-semibold text-slate-100">
                    Latest High-Risk Alerts
                  </h2>
                </div>
                <StatusBadge value="Simulated Alerts" tone="danger" raw />
              </div>

              {state.data.summary.high_risk_alerts.length === 0 ? (
                <EmptyState
                  title="No high or critical alerts"
                  description="Only high and critical signals appear in this alert stream."
                />
              ) : (
                <ul className="space-y-2.5">
                  {state.data.summary.high_risk_alerts.slice(0, 5).map((sig) => (
                    <li
                      key={sig.signal_id}
                      className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs text-cyan-300">
                            {sig.signal_id}
                          </span>
                          <StatusBadge value={sig.severity} />
                          <span className="text-xs font-medium text-slate-200">
                            {sig.signal_type}
                          </span>
                        </div>
                        <span className="font-mono text-[11px] text-slate-400">
                          {formatConfidencePercent(sig.confidence)}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs text-slate-400">
                        Agent: {formatLabel(sig.agent_id)} · Account{" "}
                        <code className="text-slate-200">{sig.account_id}</code>{" "}
                        · {formatUtcTimestamp(sig.observed_at)}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-slate-100">
                    Recent Simulated Event Feed
                  </h2>
                  <p className="text-xs text-slate-400">
                    Synthetic telemetry processed by Developer 1 pipeline
                  </p>
                </div>
                <StatusBadge value="Simulated Feed" tone="neutral" raw />
              </div>

              {state.data.summary.recent_events.length === 0 ? (
                <EmptyState
                  title="No simulated events processed"
                  description="Seed fixtures or run the synthetic pipeline to view event telemetry."
                />
              ) : (
                <ul className="divide-y divide-slate-800/80">
                  {state.data.summary.recent_events.slice(0, 6).map((evt) => (
                    <li
                      key={evt.event_id}
                      className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs text-cyan-300">
                            {evt.event_id}
                          </span>
                          <span className="text-xs font-medium text-slate-100">
                            {formatLabel(evt.event_type)}
                          </span>
                        </div>
                        <p className="mt-0.5 text-xs text-slate-400">
                          Account{" "}
                          <code className="text-slate-300">
                            {evt.account_id}
                          </code>{" "}
                          · {formatLabel(evt.channel)}
                          {evt.device_id ? ` · ${evt.device_id}` : ""}
                        </p>
                      </div>
                      <span className="shrink-0 font-mono text-[11px] text-slate-500">
                        {formatUtcTimestamp(evt.event_timestamp)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
