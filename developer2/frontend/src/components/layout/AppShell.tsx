import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ChevronRight,
  FileSearch,
  FlaskConical,
  Menu,
  RefreshCw,
  Shield,
  ShieldAlert,
  UserCheck,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { fetchHealth } from "@/lib/api-client";
import { APP_CONFIG } from "@/lib/constants";

interface Breadcrumb {
  label: string;
  to?: string;
}

const NAV_ITEMS = [
  {
    to: "/investigations",
    label: "Investigation Workspace",
    icon: ShieldAlert,
  },
  {
    to: "/audit",
    label: "Decision Audit",
    icon: FileSearch,
  },
  {
    to: "/benchmarks",
    label: "Benchmark Lab",
    icon: FlaskConical,
  },
];

function deriveMeta(pathname: string): {
  title: string;
  breadcrumbs: Breadcrumb[];
} {
  if (pathname.startsWith("/investigations/")) {
    const id = decodeURIComponent(pathname.replace("/investigations/", ""));
    return {
      title: `Investigation · ${id}`,
      breadcrumbs: [
        { label: "Investigation Workspace", to: "/investigations" },
        { label: id },
      ],
    };
  }
  if (pathname.startsWith("/investigations")) {
    return {
      title: "Investigation Workspace",
      breadcrumbs: [{ label: "Investigation Workspace" }],
    };
  }
  if (pathname.startsWith("/audit/")) {
    const traceId = decodeURIComponent(pathname.replace("/audit/", ""));
    return {
      title: `Audit Trace · ${traceId}`,
      breadcrumbs: [
        { label: "Decision Audit", to: "/audit" },
        { label: traceId },
      ],
    };
  }
  if (pathname.startsWith("/audit")) {
    return {
      title: "Decision Audit",
      breadcrumbs: [{ label: "Decision Audit" }],
    };
  }
  if (pathname.startsWith("/benchmarks/runs/")) {
    const runId = decodeURIComponent(pathname.replace("/benchmarks/runs/", ""));
    return {
      title: `Benchmark Run · ${runId}`,
      breadcrumbs: [
        { label: "Benchmark Lab", to: "/benchmarks" },
        { label: "Run", to: "/benchmarks" },
        { label: runId },
      ],
    };
  }
  if (pathname.startsWith("/benchmarks/experiments/")) {
    const expId = decodeURIComponent(
      pathname.replace("/benchmarks/experiments/", "")
    );
    return {
      title: `A/B Experiment · ${expId}`,
      breadcrumbs: [
        { label: "Benchmark Lab", to: "/benchmarks" },
        { label: "Experiment" },
        { label: expId },
      ],
    };
  }
  if (pathname.startsWith("/benchmarks/evaluations/")) {
    const repId = decodeURIComponent(
      pathname.replace("/benchmarks/evaluations/", "")
    );
    return {
      title: `Evaluation Report · ${repId}`,
      breadcrumbs: [
        { label: "Benchmark Lab", to: "/benchmarks" },
        { label: "Evaluation" },
        { label: repId },
      ],
    };
  }
  return {
    title: "Benchmark Lab",
    breadcrumbs: [{ label: "Benchmark Lab" }],
  };
}

export function AppShell({ children }: { children?: ReactNode }) {
  const { pathname } = useLocation();
  const queryClient = useQueryClient();
  const [mobileOpen, setMobileOpen] = useState(false);

  const healthQuery = useQuery({
    queryKey: ["backend-health"],
    queryFn: ({ signal }) => fetchHealth(signal),
    refetchInterval: 30_000,
    retry: 0,
  });

  const { title, breadcrumbs } = deriveMeta(pathname);

  const handleGlobalRefresh = () => {
    void queryClient.invalidateQueries();
  };

  const statusNode = healthQuery.isLoading ? (
    <span className="inline-flex items-center gap-1.5 rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-300">
      <span className="h-2 w-2 animate-pulse rounded-full bg-amber-400" />
      Checking :8002
    </span>
  ) : healthQuery.isError ? (
    <span
      title={
        healthQuery.error instanceof Error
          ? healthQuery.error.message
          : "Backend unreachable"
      }
      className="inline-flex items-center gap-1.5 rounded border border-rose-500/40 bg-rose-950/40 px-2.5 py-1 text-xs text-rose-300"
    >
      <span className="h-2 w-2 rounded-full bg-rose-400" />
      Backend Offline
    </span>
  ) : (
    <span className="inline-flex items-center gap-1.5 rounded border border-emerald-500/35 bg-emerald-950/30 px-2.5 py-1 text-xs text-emerald-300">
      <span className="h-2 w-2 rounded-full bg-emerald-400" />
      Backend Online · {healthQuery.data?.database.database_path}
    </span>
  );

  const sidebarBody = (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="flex items-center gap-2.5 border-b border-slate-800 px-4 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded border border-blue-500/40 bg-blue-500/10 text-blue-300">
            <Shield className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-slate-100">
              TrailGuard
            </div>
            <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
              Dev 2 · ATO Defence
            </div>
          </div>
        </div>

        <nav aria-label="Primary Navigation" className="space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-md px-3 py-2 text-xs font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400 ${
                    isActive
                      ? "border border-blue-500/35 bg-blue-500/15 text-blue-200"
                      : "border border-transparent text-slate-300 hover:bg-slate-900 hover:text-slate-100"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>

      <div className="space-y-2 border-t border-slate-800 p-4 text-xs">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Runtime Status
        </div>
        <div>{statusNode}</div>
        <div className="rounded border border-slate-800 bg-slate-900/70 px-2.5 py-2 font-mono text-[11px] text-slate-400">
          <div>
            ENV:{" "}
            <span className="text-slate-200">
              {healthQuery.data?.environment ?? "unknown"}
            </span>
          </div>
          <div className="mt-0.5 truncate" title={APP_CONFIG.apiBaseUrl}>
            API: <span className="text-slate-200">{APP_CONFIG.apiBaseUrl}</span>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 lg:flex">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-800 bg-slate-950 lg:block">
        <div className="sticky top-0 h-screen">{sidebarBody}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 w-64 border-r border-slate-800 bg-slate-950">
            <button
              type="button"
              aria-label="Close navigation"
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-3 rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarBody}
          </aside>
        </div>
      ) : null}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950/95 backdrop-blur">
          <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                aria-label="Open navigation"
                onClick={() => setMobileOpen(true)}
                className="rounded border border-slate-800 p-1.5 text-slate-300 hover:bg-slate-900 lg:hidden"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div className="min-w-0">
                <nav
                  aria-label="Breadcrumb"
                  className="flex items-center gap-1 text-[11px] text-slate-400"
                >
                  <span>TrailGuard</span>
                  {breadcrumbs.map((crumb, idx) => (
                    <span key={idx} className="inline-flex items-center gap-1">
                      <ChevronRight className="h-3 w-3 text-slate-600" />
                      {crumb.to ? (
                        <Link
                          to={crumb.to}
                          className="hover:text-slate-200 hover:underline"
                        >
                          {crumb.label}
                        </Link>
                      ) : (
                        <span className="truncate font-mono text-slate-300">
                          {crumb.label}
                        </span>
                      )}
                    </span>
                  ))}
                </nav>
                <h1 className="truncate text-base font-semibold text-slate-50">
                  {title}
                </h1>
              </div>
            </div>

            <div className="flex items-center gap-2.5">
              <div className="hidden sm:block">{statusNode}</div>
              <button
                type="button"
                onClick={handleGlobalRefresh}
                className="inline-flex items-center gap-1.5 rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <div
                title="Local analyst session (authentication disabled in standalone Developer 2 workspace)"
                className="hidden items-center gap-1.5 rounded border border-slate-800 bg-slate-900/70 px-2.5 py-1.5 text-xs text-slate-300 md:inline-flex"
              >
                <UserCheck className="h-3.5 w-3.5 text-slate-400" />
                <span>Analyst (Local)</span>
              </div>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
          {children ?? <Outlet />}
        </main>
      </div>
    </div>
  );
}
