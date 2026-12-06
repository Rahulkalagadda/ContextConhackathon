import { AlertTriangle, Check, Copy, Inbox, Loader2, RefreshCw } from "lucide-react";
import { useState } from "react";
import { truncateId } from "@/lib/formatters";

export function LoadingState({
  label = "Loading data from Developer 2 backend...",
  rows = 4,
}: {
  label?: string;
  rows?: number;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-lg border border-slate-800 bg-slate-900/60 p-6"
    >
      <div className="flex items-center gap-2.5 text-sm text-slate-300">
        <Loader2 className="h-4 w-4 animate-spin text-blue-400" />
        <span>{label}</span>
      </div>
      <div className="mt-4 space-y-2.5">
        {Array.from({ length: rows }).map((_, idx) => (
          <div
            key={idx}
            className="h-9 w-full animate-pulse rounded border border-slate-800/80 bg-slate-900"
          />
        ))}
      </div>
    </div>
  );
}

export function ErrorState({
  title,
  message,
  onRetry,
}: {
  title: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-rose-500/40 bg-rose-950/25 p-5 text-slate-100"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
        <div className="min-w-0 flex-1">
          <h2 className="text-sm font-semibold text-rose-200">{title}</h2>
          <p className="mt-1 break-words text-xs leading-relaxed text-rose-200/80">
            {message}
          </p>
          {onRetry ? (
            <button
              type="button"
              onClick={onRetry}
              className="mt-3 inline-flex items-center gap-1.5 rounded border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-100 transition hover:bg-rose-500/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-400"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry Request
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-8 text-center">
      <Inbox className="mx-auto h-8 w-8 text-slate-500" />
      <h2 className="mt-3 text-sm font-semibold text-slate-200">{title}</h2>
      <p className="mx-auto mt-1 max-w-md text-xs text-slate-400">
        {description}
      </p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

export function StatCard({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "default" | "emerald" | "amber" | "rose" | "blue";
}) {
  const accent = {
    default: "text-slate-50",
    emerald: "text-emerald-300",
    amber: "text-amber-300",
    rose: "text-rose-300",
    blue: "text-blue-300",
  }[tone];

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
      <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
        {label}
      </div>
      <div className={`mt-1.5 font-mono text-xl font-semibold ${accent}`}>
        {value}
      </div>
      {hint ? <div className="mt-1 text-xs text-slate-400">{hint}</div> : null}
    </div>
  );
}

export function CopyableId({
  value,
  maxLen = 20,
}: {
  value: string;
  maxLen?: number;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      void navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    }
  };

  return (
    <span className="inline-flex items-center gap-1.5" title={value}>
      <code className="font-mono text-xs text-slate-200">
        {truncateId(value, maxLen)}
      </code>
      <button
        type="button"
        onClick={handleCopy}
        aria-label={`Copy ${value}`}
        className="rounded p-0.5 text-slate-500 transition hover:bg-slate-800 hover:text-slate-200 focus:outline-none focus-visible:ring-1 focus-visible:ring-blue-400"
      >
        {copied ? (
          <Check className="h-3 w-3 text-emerald-400" />
        ) : (
          <Copy className="h-3 w-3" />
        )}
      </button>
    </span>
  );
}
