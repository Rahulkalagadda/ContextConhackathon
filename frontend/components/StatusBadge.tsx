import { formatLabel } from "@/lib/format";

type BadgeTone =
  | "neutral"
  | "info"
  | "success"
  | "warning"
  | "danger"
  | "accent";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "bg-slate-800/80 text-slate-300 border-slate-700",
  info: "bg-sky-500/10 text-sky-300 border-sky-500/30",
  success: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  warning: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  danger: "bg-rose-500/10 text-rose-300 border-rose-500/30",
  accent: "bg-violet-500/10 text-violet-300 border-violet-500/30",
};

const VALUE_TONE_MAP: Record<string, BadgeTone> = {
  low: "info",
  medium: "warning",
  high: "danger",
  critical: "danger",
  open: "warning",
  monitoring: "info",
  escalated: "danger",
  resolved: "success",
  dismissed: "neutral",
  allow: "success",
  monitor: "info",
  step_up_mfa: "warning",
  temporary_lock: "danger",
  escalate_review: "danger",
  no_memory: "neutral",
  shared_memory: "accent",
  completed: "success",
  running: "info",
  queued: "warning",
  failed: "danger",
  provisional: "warning",
  verified: "success",
  rejected: "danger",
  insufficient_evidence: "neutral",
  active: "success",
  placeholder_dev2: "warning",
  mock: "info",
  fallback_mock: "warning",
  meko: "accent",
};

interface StatusBadgeProps {
  value: string;
  tone?: BadgeTone;
  raw?: boolean;
}

export function StatusBadge({ value, tone, raw = false }: StatusBadgeProps) {
  const resolvedTone = tone ?? VALUE_TONE_MAP[value] ?? "neutral";
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium tracking-tight ${TONE_CLASSES[resolvedTone]}`}
    >
      {raw ? value : formatLabel(value)}
    </span>
  );
}
