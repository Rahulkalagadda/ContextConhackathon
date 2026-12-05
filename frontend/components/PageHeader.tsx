import { StatusBadge } from "@/components/StatusBadge";

interface PageHeaderProps {
  title: string;
  description: string;
  badgeText?: string;
  badgeTone?: "neutral" | "info" | "success" | "warning" | "danger" | "accent";
}

export function PageHeader({
  title,
  description,
  badgeText,
  badgeTone = "info",
}: PageHeaderProps) {
  return (
    <div className="flex flex-col gap-2 border-b border-slate-800/80 pb-5 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-50">
          {title}
        </h1>
        <p className="mt-1 text-sm text-slate-400">{description}</p>
      </div>
      {badgeText ? (
        <div className="shrink-0">
          <StatusBadge value={badgeText} tone={badgeTone} raw />
        </div>
      ) : null}
    </div>
  );
}
