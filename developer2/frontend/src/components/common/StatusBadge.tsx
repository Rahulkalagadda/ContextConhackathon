import { labelize } from "@/lib/formatters";

const TONE_MAP: Record<string, string> = {
  // Risk bands & severities
  low: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  medium: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  high: "border-orange-500/30 bg-orange-500/10 text-orange-300",
  critical: "border-rose-500/40 bg-rose-500/15 text-rose-300",

  // Investigation statuses
  open: "border-cyan-500/30 bg-cyan-500/10 text-cyan-300",
  monitoring: "border-blue-500/30 bg-blue-500/10 text-blue-300",
  escalated: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  resolved: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  dismissed: "border-slate-600/50 bg-slate-800/70 text-slate-300",

  // Benchmark statuses & modes
  completed: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  running: "border-cyan-500/30 bg-cyan-500/10 text-cyan-300",
  queued: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  failed: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  no_memory: "border-slate-600/60 bg-slate-800/80 text-slate-200",
  shared_memory: "border-blue-500/35 bg-blue-500/15 text-blue-200",

  // Recommendations
  allow: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  monitor: "border-blue-500/30 bg-blue-500/10 text-blue-300",
  step_up_mfa: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  temporary_lock: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  escalate_review: "border-orange-500/35 bg-orange-500/15 text-orange-200",

  // Comparison deltas
  improved: "border-emerald-500/35 bg-emerald-500/15 text-emerald-300",
  unchanged: "border-slate-600/60 bg-slate-800/80 text-slate-300",
  regressed: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  not_comparable: "border-amber-500/30 bg-amber-500/10 text-amber-300",

  // Availability / namespaces
  resolved_status: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  partial: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  not_found: "border-orange-500/30 bg-orange-500/10 text-orange-300",
  source_unavailable: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  "SentinelX-Raw-Signals": "border-amber-500/30 bg-amber-500/10 text-amber-300",
  "SentinelX-Confirmed-Patterns": "border-emerald-500/35 bg-emerald-500/15 text-emerald-300",
};

export function StatusBadge({
  value,
  label,
}: {
  value: string;
  label?: string;
}) {
  const tone =
    TONE_MAP[value] ||
    (value === "resolved"
      ? TONE_MAP.resolved_status
      : "border-slate-700 bg-slate-800/80 text-slate-300");

  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-medium uppercase tracking-wide ${tone}`}
    >
      {label ?? labelize(value)}
    </span>
  );
}
