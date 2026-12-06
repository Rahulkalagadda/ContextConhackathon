import { QueryClient } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppProviders } from "@/app/providers";
import { AppRoutes } from "@/app/router";

function renderRoute(initialEntry: string) {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: 0 },
      mutations: { retry: false },
    },
  });
  return render(
    <AppProviders client={client}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <AppRoutes />
      </MemoryRouter>
    </AppProviders>,
  );
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Investigation Workspace & Decision Audit", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows explicit error state when backend is unreachable with zero fake rows", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
    );

    renderRoute("/investigations");

    await waitFor(() => {
      expect(
        screen.getByText(/Unable to load investigations/i),
      ).toBeInTheDocument();
    });
    expect(screen.queryByText(/acct-/i)).not.toBeInTheDocument();
  });

  it("renders investigation list, detail, and confirms PUT status update", async () => {
    let currentStatus = "open";
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return jsonResponse({
          status: "ok",
          service: "trailguard-dev2",
          workstream: "developer2",
          version: "0.1.0",
          environment: "test",
          port: 8002,
          database: { status: "connected", driver: "sqlite", database_path: ":memory:" },
          contracts_loaded: ["event.schema.json"],
          timestamp: "2026-01-01T00:00:00Z",
        });
      }
      if (url.includes("/api/v1/investigations/inv-101/detail")) {
        return jsonResponse({
          investigation: {
            investigation_id: "inv-101",
            account_id: "acct-777",
            risk_score: 88.5,
            risk_band: "critical",
            status: currentStatus,
            recommendation: "temporary_lock",
            timeline: [
              {
                timestamp: "2026-01-01T10:00:00Z",
                actor: "transaction_agent",
                event_summary: "High-value wire to unseen beneficiary",
                ref_id: "evt-1",
              },
            ],
          },
          evidence: {
            events: [
              {
                event_id: "evt-1",
                account_id: "acct-777",
                event_type: "transaction_initiated",
                event_timestamp: "2026-01-01T10:00:00Z",
                channel: "web",
                device_id: "dev-9",
                ip_address: "203.0.113.5",
                attributes: { amount: 4500 },
              },
            ],
            signals: [],
          },
          linked_entities: [
            {
              entity_type: "device",
              entity_id: "dev-9",
              relationship: "initiated_from",
              provenance_ref_ids: ["evt-1"],
            },
          ],
          unresolved_refs: [],
          evidence_source: "synthetic_fixture",
          evidence_availability: {
            events_available: true,
            signals_available: true,
            resolution_status: "resolved",
            detail: "All references resolved.",
          },
          api_version: "v1",
        });
      }
      if (
        url.endsWith("/api/v1/investigations/inv-101") &&
        init?.method === "PUT"
      ) {
        const parsed = JSON.parse(String(init.body)) as { status: string };
        currentStatus = parsed.status;
        return jsonResponse({
          investigation_id: "inv-101",
          account_id: "acct-777",
          risk_score: 88.5,
          risk_band: "critical",
          status: currentStatus,
          recommendation: "temporary_lock",
          timeline: [],
        });
      }
      if (url.includes("/api/v1/investigations")) {
        return jsonResponse({
          items: [
            {
              investigation_id: "inv-101",
              account_id: "acct-777",
              risk_score: 88.5,
              risk_band: "critical",
              status: currentStatus,
              recommendation: "temporary_lock",
              timeline: [],
            },
          ],
          total: 1,
          source: "sqlite",
          api_version: "v1",
        });
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/investigations");

    await waitFor(() => {
      expect(screen.getByText("acct-777")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("link", { name: /Inspect/i }));

    await waitFor(() => {
      expect(
        screen.getByText("High-value wire to unseen beneficiary"),
      ).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/Update Investigation Status/i), {
      target: { value: "escalated" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Change Status/i }));
    fireEvent.click(screen.getByRole("button", { name: /^Confirm$/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Status updated to "escalated"/i),
      ).toBeInTheDocument();
    });
  });

  it("renders read-only Decision Audit detail with distinct memory namespaces and zero mutation buttons", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return jsonResponse({
          status: "ok",
          service: "trailguard-dev2",
          workstream: "developer2",
          version: "0.1.0",
          environment: "test",
          port: 8002,
          database: { status: "connected", driver: "sqlite", database_path: ":memory:" },
          contracts_loaded: [],
          timestamp: "2026-01-01T00:00:00Z",
        });
      }
      if (url.includes("/api/v1/audits/trace-900/detail")) {
        return jsonResponse({
          audit: {
            trace_id: "trace-900",
            event_ids: ["evt-1"],
            signal_ids: ["sig-1"],
            memory_refs: [
              {
                namespace: "SentinelX-Raw-Signals",
                memory_id: "mem-raw-1",
                summary: "Prior failed MFA event on linked session",
              },
              {
                namespace: "SentinelX-Confirmed-Patterns",
                memory_id: "mem-pat-1",
                summary: "Confirmed beneficiary mule payout pattern",
              },
            ],
            score_components: {
              new_beneficiary: 45,
              amount_anomaly: 35,
            },
            rule_version: "txn-v1.0.0",
            recommendation: "escalate_review",
            created_at: "2026-01-01T10:05:00Z",
          },
          evidence: { events: [], signals: [] },
          unresolved_event_ids: ["evt-1"],
          unresolved_signal_ids: ["sig-1"],
          evidence_source: "sqlite",
          evidence_availability: {
            events_available: false,
            signals_available: false,
            resolution_status: "partial",
            detail: "Raw artifacts not attached.",
          },
          api_version: "v1",
        });
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/audit/trace-900");

    await waitFor(() => {
      expect(
        screen.getByText(/Read-Only Immutable Record/i),
      ).toBeInTheDocument();
    });

    expect(screen.getByText("SentinelX-Raw-Signals")).toBeInTheDocument();
    expect(
      screen.getByText("SentinelX-Confirmed-Patterns"),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /edit|delete|remove|update/i }),
    ).not.toBeInTheDocument();
  });

  it("navigates from /audit list to /audit/:traceId without mutation controls", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return jsonResponse({
          status: "ok",
          service: "trailguard-dev2",
          workstream: "developer2",
          version: "0.1.0",
          environment: "test",
          port: 8002,
          database: { status: "connected", driver: "sqlite", database_path: ":memory:" },
          contracts_loaded: [],
          timestamp: "2026-01-01T00:00:00Z",
        });
      }
      if (url.includes("/api/v1/audits/trace-900/detail")) {
        return jsonResponse({
          audit: {
            trace_id: "trace-900",
            event_ids: ["evt-1"],
            signal_ids: [],
            memory_refs: [],
            score_components: { new_beneficiary: 45 },
            rule_version: "txn-v1.0.0",
            recommendation: "escalate_review",
            created_at: "2026-01-01T10:05:00Z",
          },
          evidence: { events: [], signals: [] },
          unresolved_event_ids: ["evt-1"],
          unresolved_signal_ids: [],
          evidence_source: "sqlite",
          evidence_availability: {
            events_available: false,
            signals_available: false,
            resolution_status: "not_found",
            detail: "No events found.",
          },
          api_version: "v1",
        });
      }
      if (url.includes("/api/v1/audits")) {
        return jsonResponse({
          items: [
            {
              trace_id: "trace-900",
              event_ids: ["evt-1"],
              signal_ids: [],
              memory_refs: [],
              score_components: { new_beneficiary: 45 },
              rule_version: "txn-v1.0.0",
              recommendation: "escalate_review",
              created_at: "2026-01-01T10:05:00Z",
            },
          ],
          total: 1,
          source: "sqlite",
          api_version: "v1",
        });
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/audit");

    await waitFor(() => {
      expect(screen.getByText("txn-v1.0.0")).toBeInTheDocument();
    });

    expect(
      screen.queryByRole("button", { name: /edit|delete|remove|update/i }),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("link", { name: /Trace/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Read-Only Immutable Record/i),
      ).toBeInTheDocument();
    });
  });
});
