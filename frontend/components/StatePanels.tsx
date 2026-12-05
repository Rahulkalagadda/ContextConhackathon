"use client";

import { AlertTriangle, Inbox, RefreshCw } from "lucide-react";

interface LoadingStateProps {
  label?: string;
  rows?: number;
}

export function LoadingState({
  label = "Loading fixture telemetry...",
  rows = 3,
}: LoadingStateProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-xl border border-slate-800 bg-slate-900/60 p-6"
    >
      <div className="mb-4 flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-slate-400">
        <span className="h-2 w-2 animate-pulse rounded-full bg-cyan-400" />
        <span>{label}</span>
      </div>
      <div className="space-y-3">
        {Array.from({ length: rows }).map((_, index) => (
          <div
            key={index}
            className="h-14 animate-pulse rounded-lg border border-slate-800/80 bg-slate-800/40"
          />
        ))}
      </div>
    </div>
  );
}

interface ErrorStateProps {
  title?: string;
  message: string;
  onRetry?: () => void;
  onUseLocalFixtures?: () => void;
}

export function ErrorState({
  title = "Backend request failed",
  message,
  onRetry,
  onUseLocalFixtures,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-rose-500/30 bg-rose-950/20 p-6"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
          <div>
            <h3 className="text-sm font-semibold text-rose-200">{title}</h3>
            <p className="mt-1 text-sm text-rose-200/80">{message}</p>
            <p className="mt-2 text-xs text-slate-400">
              Start the Developer 1 FastAPI server on port 8001 to load live
              SQLite fixture records.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {onRetry ? (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-400/40 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-200 transition hover:bg-rose-500/20"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry Connection
            </button>
          ) : null}
          {onUseLocalFixtures ? (
            <button
              type="button"
              onClick={onUseLocalFixtures}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/70 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800"
            >
              Preview Offline Fixture Snapshot
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

interface EmptyStateProps {
  title: string;
  description: string;
}

export function EmptyState({ title, description }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-900/40 px-6 py-12 text-center">
      <Inbox className="h-8 w-8 text-slate-500" />
      <h3 className="mt-3 text-sm font-semibold text-slate-200">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-slate-400">{description}</p>
    </div>
  );
}
