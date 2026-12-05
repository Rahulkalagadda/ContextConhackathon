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
import type {
  AgentAnalyzeRequest,
  AgentAnalyzeResponse,
  AgentListResponse,
  ConfirmedPatternListResponse,
  CorrelationAnalyzeResponse,
  CorrelationCandidate,
  IntelligenceSummaryResponse,
  RawSignalListResponse,
  RiskAssessment,
  VerificationDecisionResult,
} from "@/types/intelligence";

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

async function requestJson<T>(
  path: string,
  options: { method?: "GET" | "POST"; body?: unknown; timeoutMs?: number } = {}
): Promise<T> {
  const { method = "GET", body, timeoutMs = 8000 } = options;
  const url = `${APP_CONFIG.apiBaseUrl}${path}`;
  const controller = new AbortController();
  const timeoutHandle = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(url, {
      method,
      headers: {
        Accept: "application/json",
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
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
  return requestJson<HealthResponse>("/health");
}

export function fetchEvents(): Promise<ApiListResponse<EventRecord>> {
  return requestJson<ApiListResponse<EventRecord>>("/api/v1/events");
}

export function fetchSignals(): Promise<ApiListResponse<SignalRecord>> {
  return requestJson<ApiListResponse<SignalRecord>>("/api/v1/signals");
}

export function fetchInvestigations(): Promise<
  ApiListResponse<InvestigationRecord>
> {
  return requestJson<ApiListResponse<InvestigationRecord>>(
    "/api/v1/investigations"
  );
}

export function fetchAudits(): Promise<ApiListResponse<AuditRecord>> {
  return requestJson<ApiListResponse<AuditRecord>>("/api/v1/audits");
}

export function fetchBenchmarks(): Promise<ApiListResponse<BenchmarkRecord>> {
  return requestJson<ApiListResponse<BenchmarkRecord>>("/api/v1/benchmarks");
}

export function fetchMemoryFixtures(): Promise<MemoryFixturesPayload> {
  return requestJson<MemoryFixturesPayload>("/api/v1/memory");
}

export function fetchIntelligenceSummary(): Promise<IntelligenceSummaryResponse> {
  return requestJson<IntelligenceSummaryResponse>(
    "/api/v1/intelligence/summary"
  );
}

export function fetchAgents(): Promise<AgentListResponse> {
  return requestJson<AgentListResponse>("/api/v1/agents");
}

export function analyzeLoginEvents(
  payload: AgentAnalyzeRequest
): Promise<AgentAnalyzeResponse> {
  return requestJson<AgentAnalyzeResponse>("/api/v1/agents/login/analyze", {
    method: "POST",
    body: payload,
  });
}

export function analyzeDeviceEvents(
  payload: AgentAnalyzeRequest
): Promise<AgentAnalyzeResponse> {
  return requestJson<AgentAnalyzeResponse>("/api/v1/agents/device/analyze", {
    method: "POST",
    body: payload,
  });
}

export function analyzeCorrelation(payload: {
  signals?: SignalRecord[];
  signal_ids?: string[];
  window_minutes?: number;
  persist?: boolean;
}): Promise<CorrelationAnalyzeResponse> {
  return requestJson<CorrelationAnalyzeResponse>(
    "/api/v1/correlation/analyze",
    {
      method: "POST",
      body: payload,
    }
  );
}

export function verifyCandidate(payload: {
  correlation_id?: string;
  candidate?: CorrelationCandidate;
  signals?: SignalRecord[];
  persist?: boolean;
}): Promise<VerificationDecisionResult> {
  return requestJson<VerificationDecisionResult>(
    "/api/v1/verification/verify",
    {
      method: "POST",
      body: payload,
    }
  );
}

export function scoreRisk(payload: {
  signals?: SignalRecord[];
  signal_ids?: string[];
  correlation_id?: string;
  correlation?: CorrelationCandidate;
  persist?: boolean;
}): Promise<RiskAssessment> {
  return requestJson<RiskAssessment>("/api/v1/risk/score", {
    method: "POST",
    body: payload,
  });
}

export function fetchRawSignalsMemory(params?: {
  q?: string;
  severity?: string;
  agent_id?: string;
}): Promise<RawSignalListResponse> {
  const sp = new URLSearchParams();
  if (params?.q) sp.set("q", params.q);
  if (params?.severity) sp.set("severity", params.severity);
  if (params?.agent_id) sp.set("agent_id", params.agent_id);
  const qs = sp.toString();
  return requestJson<RawSignalListResponse>(
    `/api/v1/memory/raw-signals${qs ? `?${qs}` : ""}`
  );
}

export function fetchConfirmedPatternsMemory(params?: {
  q?: string;
  pattern_type?: string;
}): Promise<ConfirmedPatternListResponse> {
  const sp = new URLSearchParams();
  if (params?.q) sp.set("q", params.q);
  if (params?.pattern_type) sp.set("pattern_type", params.pattern_type);
  const qs = sp.toString();
  return requestJson<ConfirmedPatternListResponse>(
    `/api/v1/memory/confirmed-patterns${qs ? `?${qs}` : ""}`
  );
}
