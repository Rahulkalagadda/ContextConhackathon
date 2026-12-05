import { APP_CONFIG } from "@/lib/config";
import type {
  ApiListResponse,
  AuditRecord,
  BenchmarkRecord,
  EventRecord,
  HealthResponse,
  InvestigationRecord,
  SignalRecord,
} from "@/types/contracts";

export interface MemoryRawSignalFixture {
  memory_id: string;
  namespace: "SentinelX-Raw-Signals";
  account_id: string;
  source_signal_id: string;
  summary: string;
  recorded_at: string;
  tags: string[];
}

export interface MemoryConfirmedPatternFixture {
  memory_id: string;
  namespace: "SentinelX-Confirmed-Patterns";
  pattern_code: string;
  title: string;
  summary: string;
  confidence_weight: number;
  updated_at: string;
  supporting_signal_ids: string[];
}

export interface MemoryFixturesPayload {
  categories: {
    "SentinelX-Raw-Signals": MemoryRawSignalFixture[];
    "SentinelX-Confirmed-Patterns": MemoryConfirmedPatternFixture[];
  };
  source: string;
  meko_connected: boolean;
  notice: string;
}

export class ApiClientError extends Error {
  status: number | null;
  url: string;

  constructor(message: string, url: string, status: number | null = null) {
    super(message);
    this.name = "ApiClientError";
    this.url = url;
    this.status = status;
  }
}

async function fetchJson<T>(path: string, timeoutMs = 6000): Promise<T> {
  const url = `${APP_CONFIG.apiBaseUrl}${path}`;
  const controller = new AbortController();
  const timeoutHandle = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(url, {
      method: "GET",
      headers: {
        Accept: "application/json",
      },
      signal: controller.signal,
      cache: "no-store",
    });

    if (!response.ok) {
      throw new ApiClientError(
        `Backend responded with HTTP ${response.status} for ${path}`,
        url,
        response.status
      );
    }

    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    if (error instanceof Error && error.name === "AbortError") {
      throw new ApiClientError(
        `Request timed out after ${timeoutMs}ms reaching ${url}`,
        url,
        null
      );
    }
    throw new ApiClientError(
      error instanceof Error
        ? `Unable to reach SentinelX backend (${error.message})`
        : "Unable to reach SentinelX backend",
      url,
      null
    );
  } finally {
    clearTimeout(timeoutHandle);
  }
}

export function fetchHealth(): Promise<HealthResponse> {
  return fetchJson<HealthResponse>("/health");
}

export function fetchEvents(): Promise<ApiListResponse<EventRecord>> {
  return fetchJson<ApiListResponse<EventRecord>>("/api/v1/events");
}

export function fetchSignals(): Promise<ApiListResponse<SignalRecord>> {
  return fetchJson<ApiListResponse<SignalRecord>>("/api/v1/signals");
}

export function fetchInvestigations(): Promise<
  ApiListResponse<InvestigationRecord>
> {
  return fetchJson<ApiListResponse<InvestigationRecord>>(
    "/api/v1/investigations"
  );
}

export function fetchAudits(): Promise<ApiListResponse<AuditRecord>> {
  return fetchJson<ApiListResponse<AuditRecord>>("/api/v1/audits");
}

export function fetchBenchmarks(): Promise<ApiListResponse<BenchmarkRecord>> {
  return fetchJson<ApiListResponse<BenchmarkRecord>>("/api/v1/benchmarks");
}

export function fetchMemoryFixtures(): Promise<MemoryFixturesPayload> {
  return fetchJson<MemoryFixturesPayload>("/api/v1/memory");
}
