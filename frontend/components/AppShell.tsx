"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Bot,
  Database,
  FileSearch,
  FlaskConical,
  Menu,
  Shield,
  ShieldAlert,
  X,
} from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { fetchHealth } from "@/lib/api";
import { APP_CONFIG } from "@/lib/config";
import type { HealthResponse } from "@/types/contracts";

interface NavItem {
  href: string;
  label: string;
  phaseTag?: string;
  icon: ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  {
    href: "/",
    label: "Command Centre",
    icon: <Activity className="h-4 w-4" />,
  },
  {
    href: "/agents",
    label: "Agent Intelligence",
    phaseTag: "Phase 2",
    icon: <Bot className="h-4 w-4" />,
  },
  {
    href: "/memory",
    label: "Memory Explorer",
    phaseTag: "Phase 2",
    icon: <Database className="h-4 w-4" />,
  },
  {
    href: "/investigations",
    label: "Investigation Workspace",
    phaseTag: "Dev 2",
    icon: <ShieldAlert className="h-4 w-4" />,
  },
  {
    href: "/audit",
    label: "Decision Audit",
    phaseTag: "Dev 2",
    icon: <FileSearch className="h-4 w-4" />,
  },
  {
    href: "/benchmarks",
    label: "Benchmark Lab",
    phaseTag: "Dev 2",
    icon: <FlaskConical className="h-4 w-4" />,
  },
];

type HealthState =
  | { status: "checking" }
  | { status: "connected"; payload: HealthResponse }
  | { status: "disconnected"; reason: string };

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [health, setHealth] = useState<HealthState>({ status: "checking" });

  const refreshHealth = useCallback(async () => {
    setHealth({ status: "checking" });
    try {
      const data = await fetchHealth();
      setHealth({ status: "connected", payload: data });
    } catch (error) {
      setHealth({
        status: "disconnected",
        reason: error instanceof Error ? error.message : "Backend unreachable",
      });
    }
  }, []);

  useEffect(() => {
    let active = true;
    const probe = async () => {
      try {
        const data = await fetchHealth();
        if (active) {
          setHealth({ status: "connected", payload: data });
        }
      } catch (error) {
        if (active) {
          setHealth({
            status: "disconnected",
            reason:
              error instanceof Error ? error.message : "Backend unreachable",
          });
        }
      }
    };
    void probe();
    return () => {
      active = false;
    };
  }, []);

  const renderNavLinks = (onNavigate?: () => void) => (
    <nav aria-label="Primary Navigation" className="space-y-1">
      {NAV_ITEMS.map((item) => {
        const isActive =
          item.href === "/"
            ? pathname === "/"
            : pathname.startsWith(item.href);

        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            className={`flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition ${
              isActive
                ? "border border-cyan-500/30 bg-cyan-500/10 text-cyan-200"
                : "border border-transparent text-slate-300 hover:bg-slate-800/70 hover:text-slate-100"
            }`}
          >
            <span className="flex items-center gap-2.5">
              {item.icon}
              <span>{item.label}</span>
            </span>
            {item.phaseTag ? (
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-slate-400">
                {item.phaseTag}
              </span>
            ) : null}
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-[#070b12] text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden w-72 shrink-0 flex-col border-r border-slate-800/80 bg-[#0b101b] lg:flex">
        <div className="flex items-center gap-3 border-b border-slate-800/80 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-300">
            <Shield className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-slate-50">
              SentinelX
            </div>
            <div className="text-[11px] text-slate-400">
              Phase 2 Intelligence · Dev 1
            </div>
          </div>
        </div>

        <div className="flex-1 px-3 py-4">{renderNavLinks()}</div>

        <div className="border-t border-slate-800/80 p-4 text-xs">
          <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium text-slate-300">Backend API</span>
              {health.status === "connected" ? (
                <span className="inline-flex items-center gap-1.5 text-emerald-300">
                  <span className="h-2 w-2 rounded-full bg-emerald-400" />
                  Online
                </span>
              ) : health.status === "checking" ? (
                <span className="inline-flex items-center gap-1.5 text-amber-300">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-amber-400" />
                  Checking
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-rose-300">
                  <span className="h-2 w-2 rounded-full bg-rose-400" />
                  Offline
                </span>
              )}
            </div>
            <div className="mt-1.5 truncate font-mono text-[11px] text-slate-400">
              {APP_CONFIG.apiBaseUrl}
            </div>
            <div className="mt-2 text-[11px] text-slate-400">
              {health.status === "connected"
                ? `DB: ${health.payload.database.driver} (${health.payload.database.status})`
                : health.status === "disconnected"
                  ? "Start FastAPI backend on port 8001"
                  : "Probing /health..."}
            </div>
            {health.status === "connected" && health.payload.memory_provider ? (
              <div className="mt-1.5 flex items-center justify-between text-[11px]">
                <span className="text-slate-500">Memory Provider</span>
                <span className="font-mono text-cyan-300">
                  {health.payload.memory_provider.provider} (
                  {health.payload.memory_provider.status})
                </span>
              </div>
            ) : null}
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Bar */}
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-slate-800/80 bg-[#0b101b]/95 px-4 py-3 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen((prev) => !prev)}
              aria-label="Toggle navigation menu"
              className="rounded-lg border border-slate-800 bg-slate-900 p-2 text-slate-300 hover:bg-slate-800 lg:hidden"
            >
              {mobileNavOpen ? (
                <X className="h-4 w-4" />
              ) : (
                <Menu className="h-4 w-4" />
              )}
            </button>
            <div className="flex items-center gap-2 lg:hidden">
              <Shield className="h-4 w-4 text-cyan-400" />
              <span className="text-sm font-semibold text-slate-100">
                SentinelX
              </span>
            </div>
            <span className="hidden rounded-md border border-slate-800 bg-slate-900/90 px-2.5 py-1 text-xs text-slate-400 sm:inline-flex">
              Environment: {APP_CONFIG.appEnv} · Simulated Telemetry ·{" "}
              {health.status === "connected" && health.payload.memory_provider
                ? `Memory: ${health.payload.memory_provider.provider.toUpperCase()}`
                : "Mock Memory Default"}
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => void refreshHealth()}
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium transition ${
                health.status === "connected"
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/15"
                  : health.status === "checking"
                    ? "border-amber-500/30 bg-amber-500/10 text-amber-300"
                    : "border-rose-500/30 bg-rose-500/10 text-rose-300 hover:bg-rose-500/15"
              }`}
              title="Re-check FastAPI /health endpoint"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  health.status === "connected"
                    ? "bg-emerald-400"
                    : health.status === "checking"
                      ? "animate-pulse bg-amber-400"
                      : "bg-rose-400"
                }`}
              />
              <span>
                {health.status === "connected"
                  ? "Backend Connected"
                  : health.status === "checking"
                    ? "Checking Backend..."
                    : "Backend Offline"}
              </span>
            </button>
          </div>
        </header>

        {/* Mobile Nav Drawer */}
        {mobileNavOpen ? (
          <div className="border-b border-slate-800 bg-[#0b101b] p-4 lg:hidden">
            {renderNavLinks(() => setMobileNavOpen(false))}
          </div>
        ) : null}

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
