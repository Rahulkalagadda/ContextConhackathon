"use client";

import { Bot, CheckCircle2, Clock, Play } from "lucide-react";
import { useCallback, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { ErrorState, LoadingState } from "@/components/StatePanels";
import { StatusBadge } from "@/components/StatusBadge";
import {
  analyzeDeviceEvents,
  analyzeLoginEvents,
  fetchAgents,
} from "@/lib/api";
import {
  LOCAL_AGENT_SUMMARIES,
  SYNTHETIC_DEMO_ATO_SCENARIO,
} from "@/lib/fixtures";
import {
  formatConfidencePercent,
  formatLabel,
  formatUtcTimestamp,
} from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";
import type { AgentListResponse } from "@/types/intelligence";

const OFFLINE_FALLBACK: AgentListResponse = {
  agents: LOCAL_AGENT_SUMMARIES,
  api_version: "v1",
};

export default function AgentIntelligencePage() {
  const [runningAgent, setRunningAgent] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const loadAgents = useCallback(() => fetchAgents(), []);
  const { state, retry, useOfflineSnapshot } = useApiResource(
    loadAgents,
    OFFLINE_FALLBACK
  );

  const handleAnalyzeSample = async (agentId: "login_agent" | "device_agent") => {
    setRunningAgent(agentId);
    setActionMessage(null);
    try {
      const payload = {
        events: SYNTHETIC_DEMO_ATO_SCENARIO.events,
        history_events: SYNTHETIC_DEMO_ATO_SCENARIO.history_events,
        persist: true,
        write_to_raw_memory: true,
      };
      const res =
        agentId === "login_agent"
          ? await analyzeLoginEvents(payload)
          : await analyzeDeviceEvents(payload);

      setActionMessage(
        `${formatLabel(agentId)} analyzed ${res.events_analyzed} synthetic events and emitted ${res.signals_generated.length} new signal(s).`
      );
      await retry();
    } catch (error) {
      setActionMessage(
        error instanceof Error
          ? `Execution failed: ${error.message}`
          : "Agent execution failed."
      );
    } finally {
      setRunningAgent(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Agent Intelligence"
        description="Operational Developer 1 agents (Login & Device) alongside Developer 2 integration placeholders."
        badgeText="Phase 2 · Dev 1 Active / Dev 2 Placeholders"
        badgeTone="info"
      />

      {actionMessage ? (
        <div
          role="status"
          className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-3 text-xs text-cyan-100"
        >
          {actionMessage}
        </div>
      ) : null}

      {state.status === "loading" ? (
        <LoadingState label="Loading SentinelX agent telemetry..." rows={4} />
      ) : state.status === "error" ? (
        <ErrorState
          title="Could not fetch agent statuses from backend"
          message={state.message}
          onRetry={() => void retry()}
          onUseLocalFixtures={useOfflineSnapshot}
        />
      ) : (
        <>
          {state.usingOfflineSnapshot ? (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
              Showing offline local fixture agent summaries because the backend
              is unreachable.
            </div>
          ) : null}

          <section
            aria-label="SentinelX Domain Agents"
            className="grid gap-5 md:grid-cols-2"
          >
            {state.data.agents.map((agent) => {
              const isDev1Operational =
                agent.owner === "developer_1" && agent.operational;

              return (
                <article
                  key={agent.agent_id}
                  className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/70 p-6"
                >
                  <div>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="flex items-center gap-3">
                        <div
                          className={`flex h-10 w-10 items-center justify-center rounded-lg border ${
                            isDev1Operational
                              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                              : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                          }`}
                        >
                          <Bot className="h-5 w-5" />
                        </div>
                        <div>
                          <h2 className="text-base font-semibold text-slate-100">
                            {agent.name}
                          </h2>
                          <p className="font-mono text-xs text-slate-400">
                            {agent.agent_id} ·{" "}
                            {isDev1Operational ? "Developer 1" : "Developer 2"}
                          </p>
                        </div>
                      </div>
                      <StatusBadge
                        value={
                          isDev1Operational
                            ? "Operational"
                            : "Developer 2 Placeholder"
                        }
                        tone={isDev1Operational ? "success" : "warning"}
                        raw
                      />
                    </div>

                    <p className="mt-3 text-xs leading-relaxed text-slate-300">
                      {agent.notes}
                    </p>

                    {isDev1Operational ? (
                      <>
                        <div className="mt-4 grid grid-cols-3 gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
                          <div>
                            <div className="text-[11px] text-slate-400">
                              Events Analyzed
                            </div>
                            <div className="mt-0.5 font-mono text-lg font-semibold text-slate-100">
                              {agent.events_analyzed}
                            </div>
                          </div>
                          <div>
                            <div className="text-[11px] text-slate-400">
                              Signals Emitted
                            </div>
                            <div className="mt-0.5 font-mono text-lg font-semibold text-cyan-300">
                              {agent.signals_generated_count}
                            </div>
                          </div>
                          <div>
                            <div className="text-[11px] text-slate-400">
                              Last Execution
                            </div>
                            <div className="mt-1 font-mono text-[11px] text-slate-200">
                              {agent.last_executed_at
                                ? formatUtcTimestamp(agent.last_executed_at)
                                : "Not run yet"}
                            </div>
                          </div>
                        </div>

                        {agent.latest_signal ? (
                          <div className="mt-4 rounded-lg border border-slate-800 bg-slate-950/70 p-3.5 text-xs">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-slate-300">
                                Latest Signal:{" "}
                                <code className="text-cyan-300">
                                  {agent.latest_signal.signal_type}
                                </code>
                              </span>
                              <div className="flex items-center gap-1.5">
                                <StatusBadge
                                  value={agent.latest_signal.severity}
                                />
                                <span className="font-mono text-slate-300">
                                  {formatConfidencePercent(
                                    agent.latest_signal.confidence
                                  )}
                                </span>
                              </div>
                            </div>
                            <div className="mt-1.5 text-[11px] text-slate-400">
                              Signal ID: {agent.latest_signal.signal_id} ·
                              Account: {agent.latest_signal.account_id}
                            </div>
                          </div>
                        ) : (
                          <div className="mt-4 rounded-lg border border-dashed border-slate-800 p-3 text-xs text-slate-400">
                            No signals emitted yet for this agent.
                          </div>
                        )}

                        <div className="mt-4">
                          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-emerald-300">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            <span>Configured Deterministic Rules</span>
                          </div>
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {agent.configured_rules.map((rule) => (
                              <span
                                key={rule}
                                className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-200"
                              >
                                {rule}
                              </span>
                            ))}
                          </div>
                        </div>
                      </>
                    ) : (
                      <div className="mt-4 rounded-lg border border-amber-500/20 bg-amber-500/5 p-4 text-xs">
                        <div className="flex items-center gap-1.5 font-semibold text-amber-300">
                          <Clock className="h-4 w-4" />
                          <span>Non-Operational Integration Placeholder</span>
                        </div>
                        <p className="mt-1.5 leading-relaxed text-slate-300">
                          Owned independently by Developer 2. Phase 2 Developer
                          1 does not execute Transaction or Support inference.
                        </p>
                        {agent.latest_signal ? (
                          <div className="mt-3 rounded border border-slate-800 bg-slate-950/60 p-2.5 text-[11px] text-slate-400">
                            Static Fixture Signal:{" "}
                            <code className="text-slate-200">
                              {agent.latest_signal.signal_type}
                            </code>{" "}
                            ({agent.latest_signal.severity})
                          </div>
                        ) : null}
                      </div>
                    )}
                  </div>

                  {isDev1Operational ? (
                    <div className="mt-5 border-t border-slate-800/80 pt-4">
                      <button
                        type="button"
                        disabled={
                          runningAgent !== null || state.usingOfflineSnapshot
                        }
                        onClick={() =>
                          void handleAnalyzeSample(
                            agent.agent_id as "login_agent" | "device_agent"
                          )
                        }
                        className="inline-flex items-center gap-2 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 text-xs font-medium text-cyan-200 transition hover:bg-cyan-500/20 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        <Play className="h-3.5 w-3.5" />
                        {runningAgent === agent.agent_id
                          ? "Analyzing Synthetic Scenario..."
                          : "Analyze Synthetic Scenario Events"}
                      </button>
                    </div>
                  ) : null}
                </article>
              );
            })}
          </section>
        </>
      )}
    </div>
  );
}
