import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  CreditCard,
  Headphones,
  Link2,
  MonitorSmartphone,
  Shield,
} from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  CopyableId,
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/StatePanels";
import { StatusBadge } from "@/components/common/StatusBadge";
import {
  getInvestigationDetail,
  replaceInvestigation,
} from "@/features/investigations/api";
import { INVESTIGATION_STATUSES } from "@/lib/constants";
import { formatUtcTimestamp } from "@/lib/formatters";
import type { EventRecord, InvestigationStatus } from "@/types/contracts";

function TimelineActorIcon({
  actor,
  linkedEvent,
}: {
  actor: string;
  linkedEvent?: EventRecord;
}) {
  const lower = actor.toLowerCase();
  if (
    lower.includes("transaction") ||
    linkedEvent?.event_type === "transaction_initiated"
  ) {
    return <CreditCard className="h-4 w-4 text-amber-300" />;
  }
  if (
    lower.includes("support") ||
    linkedEvent?.event_type === "support_ticket" ||
    linkedEvent?.event_type === "password_reset" ||
    linkedEvent?.event_type === "mfa_challenge"
  ) {
    return <Headphones className="h-4 w-4 text-blue-300" />;
  }
  if (
    lower.includes("device") ||
    linkedEvent?.event_type === "device_change"
  ) {
    return <MonitorSmartphone className="h-4 w-4 text-cyan-300" />;
  }
  if (lower.includes("login") || linkedEvent?.event_type === "login_attempt") {
    return <Shield className="h-4 w-4 text-emerald-300" />;
  }
  return <Activity className="h-4 w-4 text-slate-400" />;
}

export function InvestigationDetailPage() {
  const { investigationId = "" } = useParams();
  const queryClient = useQueryClient();

  const detailQuery = useQuery({
    queryKey: ["investigation-detail", investigationId],
    queryFn: ({ signal }) => getInvestigationDetail(investigationId, signal),
    enabled: Boolean(investigationId),
  });

  const [selectedStatus, setSelectedStatus] = useState<
    InvestigationStatus | ""
  >("");
  const [confirming, setConfirming] = useState(false);
  const [feedback, setFeedback] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  const updateMutation = useMutation({
    mutationFn: async (nextStatus: InvestigationStatus) => {
      if (!detailQuery.data) throw new Error("Investigation data not loaded.");
      const updated = {
        ...detailQuery.data.investigation,
        status: nextStatus,
      };
      return replaceInvestigation(investigationId, updated);
    },
    onSuccess: async (updated) => {
      setConfirming(false);
      setSelectedStatus("");
      setFeedback({
        type: "success",
        text: `Status updated to "${updated.status}" via PUT /api/v1/investigations/${updated.investigation_id}.`,
      });
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["investigation-detail", investigationId],
        }),
        queryClient.invalidateQueries({ queryKey: ["investigations"] }),
      ]);
    },
    onError: (err) => {
      setConfirming(false);
      setFeedback({
        type: "error",
        text:
          err instanceof Error ? err.message : "Failed to update investigation.",
      });
    },
  });

  if (detailQuery.isLoading) {
    return (
      <LoadingState
        label={`Loading investigation ${investigationId}...`}
        rows={6}
      />
    );
  }

  if (detailQuery.isError) {
    return (
      <div className="space-y-4">
        <Link
          to="/investigations"
          className="inline-flex items-center gap-1.5 text-xs text-blue-300 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Investigation Workspace
        </Link>
        <ErrorState
          title="Unable to load investigation detail"
          message={
            detailQuery.error instanceof Error
              ? detailQuery.error.message
              : "Request failed."
          }
          onRetry={() => void detailQuery.refetch()}
        />
      </div>
    );
  }

  const data = detailQuery.data;
  if (!data) return null;

  const {
    investigation,
    evidence,
    linked_entities,
    unresolved_refs,
    evidence_source,
    evidence_availability,
  } = data;

  const eventById = new Map(evidence.events.map((e) => [e.event_id, e]));
  const signalById = new Map(evidence.signals.map((s) => [s.signal_id, s]));
  const targetStatus =
    (selectedStatus || investigation.status) as InvestigationStatus;
  const statusChanged = targetStatus !== investigation.status;

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/investigations"
          className="inline-flex items-center gap-1.5 text-xs text-blue-300 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Investigation Workspace
        </Link>
      </div>

      {/* Overview Header */}
      <section className="rounded-lg border border-slate-800 bg-slate-900/75 p-5">
        <div className="flex flex-col gap-4 border-b border-slate-800 pb-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="font-mono text-base font-semibold text-slate-50">
                {investigation.investigation_id}
              </span>
              <StatusBadge value={investigation.risk_band} />
              <StatusBadge value={investigation.status} />
              <StatusBadge value={investigation.recommendation} />
            </div>
            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400">
              <span>
                Account:{" "}
                <CopyableId value={investigation.account_id} maxLen={28} />
              </span>
              <span>
                Timeline Entries:{" "}
                <strong className="font-mono text-slate-200">
                  {investigation.timeline.length}
                </strong>
              </span>
              <span>
                Linked Entities:{" "}
                <strong className="font-mono text-slate-200">
                  {linked_entities.length}
                </strong>
              </span>
            </div>
          </div>

          <div className="flex items-center gap-6">
            <div className="text-left lg:text-right">
              <div className="text-[11px] uppercase tracking-wider text-slate-400">
                Risk Score
              </div>
              <div className="font-mono text-2xl font-semibold text-slate-50">
                {investigation.risk_score.toFixed(1)}
                <span className="text-xs text-slate-500"> / 100</span>
              </div>
            </div>
          </div>
        </div>

        {/* Status Update Controls */}
        <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label
                htmlFor="inv-status-update"
                className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
              >
                Update Investigation Status
              </label>
              <select
                id="inv-status-update"
                value={targetStatus}
                disabled={updateMutation.isPending}
                onChange={(e) => {
                  setSelectedStatus(e.target.value as InvestigationStatus);
                  setConfirming(false);
                  setFeedback(null);
                }}
                className="mt-1 rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
              >
                {INVESTIGATION_STATUSES.map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>
            </div>

            {!confirming ? (
              <button
                type="button"
                disabled={!statusChanged || updateMutation.isPending}
                onClick={() => setConfirming(true)}
                className="rounded border border-blue-500/40 bg-blue-500/15 px-3 py-1.5 text-xs font-medium text-blue-200 transition hover:bg-blue-500/25 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Change Status
              </button>
            ) : (
              <div className="flex items-center gap-2 rounded border border-amber-500/40 bg-amber-950/30 px-3 py-1.5 text-xs">
                <span className="text-amber-200">
                  Confirm transition to <strong>{targetStatus}</strong>?
                </span>
                <button
                  type="button"
                  disabled={updateMutation.isPending}
                  onClick={() => updateMutation.mutate(targetStatus)}
                  className="rounded bg-amber-500/25 px-2 py-0.5 font-medium text-amber-100 hover:bg-amber-500/40 disabled:opacity-50"
                >
                  {updateMutation.isPending ? "Saving..." : "Confirm"}
                </button>
                <button
                  type="button"
                  disabled={updateMutation.isPending}
                  onClick={() => setConfirming(false)}
                  className="rounded px-2 py-0.5 text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
              </div>
            )}
          </div>

          {feedback ? (
            <div
              role="status"
              className={`inline-flex items-center gap-1.5 rounded border px-3 py-1.5 text-xs ${
                feedback.type === "success"
                  ? "border-emerald-500/40 bg-emerald-950/30 text-emerald-200"
                  : "border-rose-500/40 bg-rose-950/30 text-rose-200"
              }`}
            >
              {feedback.type === "success" ? (
                <CheckCircle2 className="h-3.5 w-3.5" />
              ) : (
                <AlertCircle className="h-3.5 w-3.5" />
              )}
              <span>{feedback.text}</span>
            </div>
          ) : null}
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Chronological Timeline */}
        <section className="rounded-lg border border-slate-800 bg-slate-900/70 p-5 lg:col-span-7">
          <h2 className="text-sm font-semibold text-slate-100">
            Investigation Timeline
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Preserved in canonical sequence from the persisted Investigation
            record.
          </p>

          {investigation.timeline.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                title="No timeline entries"
                description="This investigation record contains an empty timeline array."
              />
            </div>
          ) : (
            <ol className="mt-4 space-y-3">
              {investigation.timeline.map((entry, idx) => {
                const linkedEvent = entry.ref_id
                  ? eventById.get(entry.ref_id)
                  : undefined;
                const linkedSignal = entry.ref_id
                  ? signalById.get(entry.ref_id)
                  : undefined;

                return (
                  <li
                    key={`${entry.timestamp}-${entry.actor}-${idx}`}
                    className="rounded-md border border-slate-800 bg-slate-950/60 p-3.5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <TimelineActorIcon
                          actor={entry.actor}
                          linkedEvent={linkedEvent}
                        />
                        <span className="font-mono text-xs font-semibold text-slate-200">
                          {entry.actor}
                        </span>
                        {linkedEvent ? (
                          <StatusBadge value={linkedEvent.event_type} />
                        ) : null}
                        {linkedSignal ? (
                          <StatusBadge value={linkedSignal.severity} />
                        ) : null}
                      </div>
                      <span className="font-mono text-[11px] text-slate-400">
                        {formatUtcTimestamp(entry.timestamp)}
                      </span>
                    </div>

                    <p className="mt-2 text-xs leading-relaxed text-slate-300">
                      {entry.event_summary}
                    </p>

                    {entry.ref_id ? (
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                        <span>Ref:</span>
                        <code className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-slate-200">
                          {entry.ref_id}
                        </code>
                        {linkedEvent ? (
                          <span className="text-emerald-300">
                            Resolved Event
                          </span>
                        ) : linkedSignal ? (
                          <span className="text-blue-300">Resolved Signal</span>
                        ) : (
                          <span className="text-amber-300">Unresolved Ref</span>
                        )}
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ol>
          )}
        </section>

        {/* Linked Entities & Evidence Panel */}
        <div className="space-y-6 lg:col-span-5">
          {/* Evidence Availability */}
          <section className="rounded-lg border border-slate-800 bg-slate-900/70 p-5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-100">
                Evidence Availability
              </h2>
              <StatusBadge value={evidence_availability.resolution_status} />
            </div>
            <dl className="mt-3 space-y-2 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-slate-400">Evidence Source</dt>
                <dd className="font-mono text-slate-200">{evidence_source}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-400">Event Provider</dt>
                <dd
                  className={
                    evidence_availability.events_available
                      ? "text-emerald-300"
                      : "text-rose-300"
                  }
                >
                  {evidence_availability.events_available
                    ? "Available"
                    : "Unavailable"}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-400">Signal Provider</dt>
                <dd
                  className={
                    evidence_availability.signals_available
                      ? "text-emerald-300"
                      : "text-amber-300"
                  }
                >
                  {evidence_availability.signals_available
                    ? "Available"
                    : "Unavailable"}
                </dd>
              </div>
            </dl>
            <p className="mt-3 rounded border border-slate-800 bg-slate-950/70 p-2.5 text-xs text-slate-300">
              {evidence_availability.detail}
            </p>

            {unresolved_refs.length > 0 ? (
              <div className="mt-3 rounded border border-amber-500/35 bg-amber-950/20 p-3">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-300">
                  Unresolved Timeline References ({unresolved_refs.length})
                </div>
                <ul className="mt-1.5 space-y-1 font-mono text-xs text-amber-200">
                  {unresolved_refs.map((ref) => (
                    <li key={ref}>{ref}</li>
                  ))}
                </ul>
              </div>
            ) : null}
          </section>

          {/* Derived Linked Entities */}
          <section className="rounded-lg border border-slate-800 bg-slate-900/70 p-5">
            <div className="flex items-center gap-2">
              <Link2 className="h-4 w-4 text-blue-300" />
              <h2 className="text-sm font-semibold text-slate-100">
                Linked Entities ({linked_entities.length})
              </h2>
            </div>
            {linked_entities.length === 0 ? (
              <p className="mt-3 text-xs text-slate-400">
                No linked entities could be derived from resolved evidence.
              </p>
            ) : (
              <ul className="mt-3 space-y-2">
                {linked_entities.map((ent) => (
                  <li
                    key={`${ent.entity_type}-${ent.entity_id}-${ent.relationship}`}
                    className="rounded border border-slate-800 bg-slate-950/60 p-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <StatusBadge value={ent.entity_type} />
                      <span className="font-mono text-[11px] text-slate-400">
                        {ent.relationship}
                      </span>
                    </div>
                    <div className="mt-1.5 font-mono text-slate-100">
                      {ent.entity_id}
                    </div>
                    <div className="mt-1 text-[11px] text-slate-400">
                      Provenance:{" "}
                      <span className="font-mono text-slate-300">
                        {ent.provenance_ref_ids.join(", ")}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>

      {/* Resolved Evidence Details */}
      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-5">
          <h2 className="text-sm font-semibold text-slate-100">
            Resolved Events ({evidence.events.length})
          </h2>
          {evidence.events.length === 0 ? (
            <p className="mt-3 text-xs text-slate-400">
              {evidence_availability.events_available
                ? "No referenced event IDs resolved from the evidence store."
                : "Event evidence source is unavailable."}
            </p>
          ) : (
            <div className="mt-3 space-y-3">
              {evidence.events.map((evt) => (
                <article
                  key={evt.event_id}
                  className="rounded border border-slate-800 bg-slate-950/60 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-slate-100">
                      {evt.event_id}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <StatusBadge value={evt.event_type} />
                      <StatusBadge value={evt.channel} />
                    </div>
                  </div>
                  <div className="mt-1.5 text-[11px] text-slate-400">
                    {formatUtcTimestamp(evt.event_timestamp)} · Device:{" "}
                    <code className="text-slate-200">
                      {evt.device_id ?? "none"}
                    </code>{" "}
                    · IP:{" "}
                    <code className="text-slate-200">
                      {evt.ip_address ?? "none"}
                    </code>
                  </div>
                  <pre className="mt-2 overflow-x-auto rounded bg-slate-900 p-2 font-mono text-[11px] text-slate-300">
                    {JSON.stringify(evt.attributes, null, 2)}
                  </pre>
                </article>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-5">
          <h2 className="text-sm font-semibold text-slate-100">
            Resolved Signals ({evidence.signals.length})
          </h2>
          {evidence.signals.length === 0 ? (
            <p className="mt-3 text-xs text-slate-400">
              {evidence_availability.signals_available
                ? "No referenced signal IDs resolved from the signal store."
                : "Signal evidence store is unavailable in the current standalone configuration."}
            </p>
          ) : (
            <div className="mt-3 space-y-3">
              {evidence.signals.map((sig) => (
                <article
                  key={sig.signal_id}
                  className="rounded border border-slate-800 bg-slate-950/60 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-slate-100">
                      {sig.signal_type}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <StatusBadge value={sig.severity} />
                      <StatusBadge value={sig.recommended_action} />
                    </div>
                  </div>
                  <div className="mt-1 text-[11px] text-slate-400">
                    Agent: <code className="text-slate-200">{sig.agent_id}</code>{" "}
                    · Confidence:{" "}
                    <code className="text-slate-200">
                      {(sig.confidence * 100).toFixed(0)}%
                    </code>{" "}
                    · {formatUtcTimestamp(sig.observed_at)}
                  </div>
                  <ul className="mt-2 space-y-1">
                    {sig.evidence.map((item, idx) => (
                      <li
                        key={`${sig.signal_id}-ev-${idx}`}
                        className="rounded bg-slate-900 px-2 py-1 text-[11px] text-slate-300"
                      >
                        <code className="text-blue-300">{item.key}</code> ={" "}
                        <code className="text-slate-100">
                          {String(item.value)}
                        </code>{" "}
                        — {item.description}
                      </li>
                    ))}
                  </ul>
                </article>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
