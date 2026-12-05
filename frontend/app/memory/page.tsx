"use client";

import { Database, Layers, Search, ShieldCheck } from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/StatePanels";
import { StatusBadge } from "@/components/StatusBadge";
import {
  fetchConfirmedPatternsMemory,
  fetchRawSignalsMemory,
} from "@/lib/api";
import {
  LOCAL_CONFIRMED_PATTERN_RECORDS,
  LOCAL_RAW_SIGNAL_RECORDS,
} from "@/lib/fixtures";
import { formatConfidencePercent, formatUtcTimestamp } from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";
import type {
  ConfirmedPatternMemoryRecord,
  RawSignalMemoryRecord,
} from "@/types/intelligence";

interface MemoryExplorerData {
  rawSignals: RawSignalMemoryRecord[];
  confirmedPatterns: ConfirmedPatternMemoryRecord[];
  provider: "mock" | "meko";
}

const OFFLINE_FALLBACK: MemoryExplorerData = {
  rawSignals: LOCAL_RAW_SIGNAL_RECORDS,
  confirmedPatterns: LOCAL_CONFIRMED_PATTERN_RECORDS,
  provider: "mock",
};

export default function MemoryExplorerPage() {
  const [activeTab, setActiveTab] = useState<"raw" | "patterns">("raw");
  const [searchText, setSearchText] = useState("");
  const [severityFilter, setSeverityFilter] = useState("all");
  const [agentFilter, setAgentFilter] = useState("all");
  const [selectedRawId, setSelectedRawId] = useState<string | null>(null);
  const [selectedPatternId, setSelectedPatternId] = useState<string | null>(
    null
  );

  const loadMemory = useCallback(async (): Promise<MemoryExplorerData> => {
    const [rawRes, patRes] = await Promise.all([
      fetchRawSignalsMemory(),
      fetchConfirmedPatternsMemory(),
    ]);
    return {
      rawSignals: rawRes.items,
      confirmedPatterns: patRes.items,
      provider: patRes.provider,
    };
  }, []);

  const { state, retry, useOfflineSnapshot } = useApiResource(
    loadMemory,
    OFFLINE_FALLBACK
  );

  const filteredRawSignals = useMemo(() => {
    if (state.status !== "ready") return [];
    const q = searchText.trim().toLowerCase();
    return state.data.rawSignals.filter((item) => {
      if (severityFilter !== "all" && item.severity !== severityFilter) {
        return false;
      }
      if (agentFilter !== "all" && item.agent_id !== agentFilter) {
        return false;
      }
      if (!q) return true;
      const haystack = [
        item.memory_id,
        item.signal_id,
        item.account_id,
        item.signal_type,
        ...item.source_event_ids,
        ...item.evidence.map((e) => e.description),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [state, searchText, severityFilter, agentFilter]);

  const filteredPatterns = useMemo(() => {
    if (state.status !== "ready") return [];
    const q = searchText.trim().toLowerCase();
    return state.data.confirmedPatterns.filter((item) => {
      if (!q) return true;
      const haystack = [
        item.pattern_id,
        item.pattern_type,
        item.description,
        item.verification_method,
        ...item.source_signal_ids,
        ...item.related_identifiers.account_ids,
        ...item.related_identifiers.device_ids,
        ...item.related_identifiers.ip_addresses,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [state, searchText]);

  const selectedRaw =
    filteredRawSignals.find((r) => r.memory_id === selectedRawId) ??
    filteredRawSignals[0] ??
    null;
  const selectedPattern =
    filteredPatterns.find((p) => p.pattern_id === selectedPatternId) ??
    filteredPatterns[0] ??
    null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Memory Explorer"
        description="Inspect provisional SentinelX-Raw-Signals and verified SentinelX-Confirmed-Patterns with provenance."
        badgeText={
          state.status === "ready"
            ? `Provider: ${state.data.provider.toUpperCase()}`
            : "Memory Adapter"
        }
        badgeTone="accent"
      />

      {/* Explicit Governance Rule Notice */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 px-4 py-3 text-xs text-slate-300">
        <span className="font-semibold text-emerald-300">
          Verification Governance:
        </span>{" "}
        Raw signals remain{" "}
        <StatusBadge value="provisional" /> and cannot be manually marked{" "}
        <StatusBadge value="verified" /> in the UI. Confirmed patterns are
        created exclusively by the deterministic backend Verification Service (
        <code>POST /api/v1/verification/verify</code>), which also tracks{" "}
        <StatusBadge value="rejected" /> and{" "}
        <StatusBadge value="insufficient_evidence" /> decisions without
        promoting them.
      </div>

      {/* Tabs + Search/Filter Controls */}
      <div className="flex flex-col gap-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4 lg:flex-row lg:items-center lg:justify-between">
        <div role="tablist" aria-label="Memory Datapacks" className="flex gap-2">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "raw"}
            onClick={() => setActiveTab("raw")}
            className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-semibold transition ${
              activeTab === "raw"
                ? "border-cyan-500/40 bg-cyan-500/15 text-cyan-200"
                : "border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200"
            }`}
          >
            <Database className="h-3.5 w-3.5" />
            <span>Raw Signals</span>
            {state.status === "ready" ? (
              <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                {state.data.rawSignals.length}
              </span>
            ) : null}
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "patterns"}
            onClick={() => setActiveTab("patterns")}
            className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-semibold transition ${
              activeTab === "patterns"
                ? "border-violet-500/40 bg-violet-500/15 text-violet-200"
                : "border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            <span>Confirmed Patterns</span>
            {state.status === "ready" ? (
              <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                {state.data.confirmedPatterns.length}
              </span>
            ) : null}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <label className="relative flex-1 sm:w-64 sm:flex-none">
            <span className="sr-only">Search memory records</span>
            <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
            <input
              type="search"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Filter ID, account, device, IP..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-500 focus:outline-none"
            />
          </label>

          {activeTab === "raw" ? (
            <>
              <select
                aria-label="Filter by severity"
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
              >
                <option value="all">All Severities</option>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>

              <select
                aria-label="Filter by agent"
                value={agentFilter}
                onChange={(e) => setAgentFilter(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
              >
                <option value="all">All Agents</option>
                <option value="login_agent">Login Agent</option>
                <option value="device_agent">Device Agent</option>
                <option value="transaction_agent">Transaction Agent</option>
                <option value="support_agent">Support Agent</option>
              </select>
            </>
          ) : null}
        </div>
      </div>

      {state.status === "loading" ? (
        <LoadingState label="Loading collective memory datapacks..." rows={4} />
      ) : state.status === "error" ? (
        <ErrorState
          title="Could not fetch collective memory records"
          message={state.message}
          onRetry={() => void retry()}
          onUseLocalFixtures={useOfflineSnapshot}
        />
      ) : activeTab === "raw" ? (
        <div className="grid gap-6 lg:grid-cols-5">
          {/* Raw Signals List */}
          <div className="space-y-3 lg:col-span-3">
            {filteredRawSignals.length === 0 ? (
              <EmptyState
                title="No matching raw signals"
                description="No provisional records in SentinelX-Raw-Signals matched your filters."
              />
            ) : (
              filteredRawSignals.map((entry) => {
                const isSelected = selectedRaw?.memory_id === entry.memory_id;
                return (
                  <button
                    key={entry.memory_id}
                    type="button"
                    onClick={() => setSelectedRawId(entry.memory_id)}
                    className={`w-full rounded-xl border p-4 text-left transition ${
                      isSelected
                        ? "border-cyan-500/50 bg-slate-900"
                        : "border-slate-800 bg-slate-900/60 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-cyan-300">
                          {entry.memory_id}
                        </span>
                        <StatusBadge value={entry.status} />
                        <StatusBadge value={entry.severity} />
                      </div>
                      <span className="font-mono text-[11px] text-slate-400">
                        {formatConfidencePercent(entry.confidence)}
                      </span>
                    </div>
                    <div className="mt-2 text-sm font-medium text-slate-100">
                      {entry.signal_type}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                      <span>Agent: {entry.agent_id}</span>
                      <span>·</span>
                      <span>
                        Account:{" "}
                        <code className="text-slate-200">
                          {entry.account_id}
                        </code>
                      </span>
                      <span>·</span>
                      <span>
                        Events:{" "}
                        <code className="text-slate-200">
                          {entry.source_event_ids.join(", ")}
                        </code>
                      </span>
                    </div>
                    <div className="mt-1.5 font-mono text-[11px] text-slate-500">
                      Observed: {formatUtcTimestamp(entry.observed_at)}
                    </div>
                  </button>
                );
              })
            )}
          </div>

          {/* Raw Signal Detail Inspector */}
          <aside className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-2">
            <h2 className="text-sm font-semibold text-slate-100">
              Raw Signal Detail
            </h2>
            {selectedRaw ? (
              <div className="mt-4 space-y-4 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-cyan-300">
                    {selectedRaw.memory_id}
                  </span>
                  <StatusBadge value={selectedRaw.status} />
                </div>
                <dl className="space-y-1.5 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-400">Datapack</dt>
                    <dd className="font-mono text-slate-200">
                      {selectedRaw.datapack}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-400">Signal ID</dt>
                    <dd className="font-mono text-slate-200">
                      {selectedRaw.signal_id}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-400">Source Events</dt>
                    <dd className="font-mono text-slate-200">
                      {selectedRaw.source_event_ids.join(", ")}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-400">Observed At</dt>
                    <dd className="font-mono text-slate-200">
                      {formatUtcTimestamp(selectedRaw.observed_at)}
                    </dd>
                  </div>
                </dl>

                <div>
                  <h3 className="font-semibold uppercase tracking-wider text-slate-400">
                    Evidence ({selectedRaw.evidence.length})
                  </h3>
                  <ul className="mt-2 space-y-2">
                    {selectedRaw.evidence.map((ev, idx) => (
                      <li
                        key={`${ev.key}-${idx}`}
                        className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5"
                      >
                        <div className="font-mono text-cyan-300">
                          {ev.key}: {String(ev.value)}
                        </div>
                        <p className="mt-1 text-slate-300">{ev.description}</p>
                      </li>
                    ))}
                  </ul>
                </div>

                <div>
                  <h3 className="font-semibold uppercase tracking-wider text-slate-400">
                    Related Entities ({selectedRaw.related_entities.length})
                  </h3>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {selectedRaw.related_entities.map((ent, idx) => (
                      <span
                        key={`${ent.entity_id}-${idx}`}
                        className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-200"
                      >
                        {ent.entity_type}:{ent.entity_id}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <p className="mt-4 text-xs text-slate-400">
                Select a provisional raw signal to inspect its evidence.
              </p>
            )}
          </aside>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-5">
          {/* Confirmed Patterns List */}
          <div className="space-y-3 lg:col-span-3">
            {filteredPatterns.length === 0 ? (
              <EmptyState
                title="No matching confirmed patterns"
                description="No verified patterns in SentinelX-Confirmed-Patterns matched your search."
              />
            ) : (
              filteredPatterns.map((pattern) => {
                const isSelected =
                  selectedPattern?.pattern_id === pattern.pattern_id;
                return (
                  <button
                    key={pattern.pattern_id}
                    type="button"
                    onClick={() => setSelectedPatternId(pattern.pattern_id)}
                    className={`w-full rounded-xl border p-4 text-left transition ${
                      isSelected
                        ? "border-violet-500/50 bg-slate-900"
                        : "border-slate-800 bg-slate-900/60 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-violet-300">
                          {pattern.pattern_id}
                        </span>
                        <StatusBadge value={pattern.status} />
                      </div>
                      <span className="font-mono text-[11px] text-emerald-300">
                        {formatConfidencePercent(pattern.confidence)} conf
                      </span>
                    </div>
                    <div className="mt-2 text-sm font-medium text-slate-100">
                      {pattern.pattern_type}
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-300">
                      {pattern.description}
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                      <span>
                        Method:{" "}
                        <code className="text-slate-200">
                          {pattern.verification_method}
                        </code>
                      </span>
                      <span>·</span>
                      <span>
                        Signals:{" "}
                        <code className="text-cyan-300">
                          {pattern.source_signal_ids.join(", ")}
                        </code>
                      </span>
                    </div>
                    <div className="mt-1 font-mono text-[11px] text-slate-500">
                      Created: {formatUtcTimestamp(pattern.created_at)}
                    </div>
                  </button>
                );
              })
            )}
          </div>

          {/* Confirmed Pattern Provenance Detail */}
          <aside className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-2">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              <h2 className="text-sm font-semibold text-slate-100">
                Confirmed Pattern & Provenance
              </h2>
            </div>

            {selectedPattern ? (
              <div className="mt-4 space-y-4 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-violet-300">
                    {selectedPattern.pattern_id}
                  </span>
                  <StatusBadge value={selectedPattern.verification_result} />
                </div>

                <dl className="space-y-1.5 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-400">Verified By</dt>
                    <dd className="font-mono text-slate-200">
                      {selectedPattern.provenance.verified_by}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-400">Rule Version</dt>
                    <dd className="font-mono text-slate-200">
                      {selectedPattern.provenance.rule_version}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-400">Correlation ID</dt>
                    <dd className="font-mono text-cyan-300">
                      {selectedPattern.provenance.correlation_id ?? "—"}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-400">Source Events</dt>
                    <dd className="font-mono text-slate-200">
                      {selectedPattern.source_event_ids.join(", ")}
                    </dd>
                  </div>
                </dl>

                <div>
                  <h3 className="font-semibold uppercase tracking-wider text-slate-400">
                    Verification Reason Codes
                  </h3>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {selectedPattern.provenance.reason_codes.map(
                      (code, index) => (
                        <span
                          key={`${selectedPattern.pattern_id}-rc-${code}-${index}`}
                          className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono text-[11px] text-emerald-200"
                        >
                          {code}
                        </span>
                      )
                    )}
                  </div>
                </div>

                <div>
                  <h3 className="font-semibold uppercase tracking-wider text-slate-400">
                    Related Identifiers
                  </h3>
                  <div className="mt-2 space-y-1 rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 font-mono text-[11px] text-slate-300">
                    <div>
                      Accounts:{" "}
                      {selectedPattern.related_identifiers.account_ids.join(
                        ", "
                      ) || "none"}
                    </div>
                    <div>
                      Devices:{" "}
                      {selectedPattern.related_identifiers.device_ids.join(
                        ", "
                      ) || "none"}
                    </div>
                    <div>
                      IPs:{" "}
                      {selectedPattern.related_identifiers.ip_addresses.join(
                        ", "
                      ) || "none"}
                    </div>
                  </div>
                </div>

                {selectedPattern.provenance.evidence_summary.length > 0 ? (
                  <div>
                    <h3 className="font-semibold uppercase tracking-wider text-slate-400">
                      Provenance Evidence Summary
                    </h3>
                    <ul className="mt-2 space-y-1.5 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-slate-300">
                      {selectedPattern.provenance.evidence_summary.map(
                        (line, index) => (
                          <li key={`${selectedPattern.pattern_id}-ev-${index}`}>
                            • {line}
                          </li>
                        )
                      )}
                    </ul>
                  </div>
                ) : null}
              </div>
            ) : (
              <p className="mt-4 text-xs text-slate-400">
                Select a verified pattern to view its source provenance.
              </p>
            )}
          </aside>
        </div>
      )}
    </div>
  );
}
