import { Bot, CheckCircle2, Clock } from "lucide-react";
import { PageHeader } from "@/components/PageHeader";
import { PhaseNoticeBanner } from "@/components/PhaseNoticeBanner";
import { StatusBadge } from "@/components/StatusBadge";
import { AGENT_PLACEHOLDERS } from "@/lib/fixtures";

export default function AgentIntelligencePage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Agent Intelligence"
        description="Static Phase 1 overview of SentinelX's four specialized account-takeover domain agents."
        badgeText="Static Placeholder · Phase 1"
        badgeTone="warning"
      />

      <PhaseNoticeBanner
        title="Domain Agents Are Not Active Yet"
        description="This view presents the frozen `agent_id` contract definitions and planned responsibilities for the four SentinelX agents. No live agent inference, correlation, or automated response executes in Phase 1."
        deferredItems={[
          "Login Agent scoring rules",
          "Device Agent fingerprint matching",
          "Transaction Agent anomaly models",
          "Support Agent social-engineering NLP",
        ]}
      />

      <section
        aria-label="SentinelX Domain Agents"
        className="grid gap-5 md:grid-cols-2"
      >
        {AGENT_PLACEHOLDERS.map((agent) => (
          <article
            key={agent.agent_id}
            className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/70 p-6"
          >
            <div>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-300">
                    <Bot className="h-5 w-5" />
                  </div>
                  <div>
                    <h2 className="text-base font-semibold text-slate-100">
                      {agent.name}
                    </h2>
                    <p className="font-mono text-xs text-slate-400">
                      {agent.agent_id} · {agent.domain}
                    </p>
                  </div>
                </div>
                <StatusBadge
                  value="Placeholder Only"
                  tone="warning"
                  raw
                />
              </div>

              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/5 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    <span>Implemented (Phase 1)</span>
                  </div>
                  <ul className="mt-2 space-y-1.5 text-xs text-slate-300">
                    {agent.implementedInPhase1.map((item) => (
                      <li key={item} className="leading-relaxed">
                        • {item}
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-300">
                    <Clock className="h-3.5 w-3.5" />
                    <span>Planned (Phase 2)</span>
                  </div>
                  <ul className="mt-2 space-y-1.5 text-xs text-slate-400">
                    {agent.plannedInPhase2.map((item) => (
                      <li key={item} className="leading-relaxed">
                        • {item}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>

            <div className="mt-5 border-t border-slate-800/80 pt-4 text-xs">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-slate-400">Monitored events:</span>
                {agent.monitoredEventTypes.map((evtType) => (
                  <span
                    key={evtType}
                    className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-200"
                  >
                    {evtType}
                  </span>
                ))}
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <span className="text-slate-400">Fixture signal sample:</span>
                {agent.emittedSignalExamples.map((sigType) => (
                  <span
                    key={sigType}
                    className="font-mono text-[11px] text-cyan-300"
                  >
                    {sigType}
                  </span>
                ))}
              </div>
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}
