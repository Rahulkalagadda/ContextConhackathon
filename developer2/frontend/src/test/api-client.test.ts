import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiClientError,
  apiDownloadText,
  apiRequest,
} from "@/lib/api-client";
import {
  formatMetricNumber,
  formatMetricRatio,
  truncateId,
} from "@/lib/formatters";

describe("formatters", () => {
  it("renders null and undefined metrics strictly as N/A without coercing to zero", () => {
    expect(formatMetricRatio(null)).toBe("N/A");
    expect(formatMetricRatio(undefined)).toBe("N/A");
    expect(formatMetricNumber(null)).toBe("N/A");
    expect(formatMetricNumber(undefined)).toBe("N/A");
    expect(formatMetricRatio(0)).toBe("0.00%");
    expect(formatMetricRatio(0.875, 3)).toBe("87.500%");
    expect(formatMetricNumber(12.345, 2)).toBe("12.35");
  });

  it("truncates long identifiers cleanly", () => {
    expect(truncateId("short-id", 20)).toBe("short-id");
    expect(truncateId("eval-report-abcdef1234567890", 18)).toBe(
      "eval-report-abc...",
    );
  });
});

describe("api-client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("parses JSON responses and throws structured ApiClientError on backend error envelopes", async () => {
    const okFetch = vi.fn().mockResolvedValueOnce(
      new Response(JSON.stringify({ status: "ok" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", okFetch);

    const okResult = await apiRequest<{ status: string }>("/health");
    expect(okResult.status).toBe("ok");

    const errFetch = vi.fn().mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          detail: "Investigation missing",
          error_code: "INVESTIGATION_NOT_FOUND",
        }),
        { status: 404, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", errFetch);

    await expect(
      apiRequest("/api/v1/investigations/missing"),
    ).rejects.toMatchObject({
      name: "ApiClientError",
      status: 404,
      errorCode: "INVESTIGATION_NOT_FOUND",
      message: "Investigation missing",
    } satisfies Partial<ApiClientError>);
  });

  it("extracts filename and text content on export downloads", async () => {
    const dlFetch = vi.fn().mockResolvedValueOnce(
      new Response("metric,no_memory\nprecision,0.90", {
        status: 200,
        headers: {
          "Content-Type": "text/csv",
          "Content-Disposition": 'attachment; filename="report-1.csv"',
        },
      }),
    );
    vi.stubGlobal("fetch", dlFetch);

    const res = await apiDownloadText(
      "/api/v1/benchmarks/evaluation-reports/r1/export?format=csv",
    );
    expect(res.filename).toBe("report-1.csv");
    expect(res.content).toContain("metric,no_memory");
  });
});
