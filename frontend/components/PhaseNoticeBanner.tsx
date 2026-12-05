import { Info } from "lucide-react";

interface PhaseNoticeBannerProps {
  title: string;
  description: string;
  deferredItems?: string[];
}

export function PhaseNoticeBanner({
  title,
  description,
  deferredItems,
}: PhaseNoticeBannerProps) {
  return (
    <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4">
      <div className="flex items-start gap-3">
        <Info className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold text-amber-200">{title}</h2>
            <span className="rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium uppercase tracking-wider text-amber-300">
              Phase 1 Scope
            </span>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-slate-300">
            {description}
          </p>
          {deferredItems && deferredItems.length > 0 ? (
            <ul className="mt-2.5 flex flex-wrap gap-2">
              {deferredItems.map((item) => (
                <li
                  key={item}
                  className="rounded-md border border-slate-800 bg-slate-900/80 px-2.5 py-1 text-[11px] text-slate-400"
                >
                  Planned Phase 2: {item}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </div>
    </div>
  );
}
