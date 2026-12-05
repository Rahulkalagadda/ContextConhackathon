import type { ReactNode } from "react";

interface StatCardProps {
  label: string;
  value: string | number;
  subtitle: string;
  icon: ReactNode;
  accentClass?: string;
}

export function StatCard({
  label,
  value,
  subtitle,
  icon,
  accentClass = "text-cyan-400",
}: StatCardProps) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="flex items-center justify-between gap-3">
        <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
          {label}
        </span>
        <span className={accentClass}>{icon}</span>
      </div>
      <div className="mt-3 text-3xl font-semibold tracking-tight text-slate-50">
        {value}
      </div>
      <p className="mt-1.5 text-xs text-slate-400">{subtitle}</p>
    </div>
  );
}
