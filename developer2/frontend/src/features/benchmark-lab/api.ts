import { APP_CONFIG } from "@/lib/constants";
import { apiRequest } from "@/lib/api-client";
import type {
  ApiListResponse,
  BenchmarkCompareResponse,
  BenchmarkResultsResponse,
} from "@/types/api";
import type {
  BenchmarkMode,
  BenchmarkRecord,
  BenchmarkStatus,
} from "@/types/contracts";

const BASE = `${APP_CONFIG.apiPrefix}/benchmarks`;

export interface RunBenchmarkPayload {
  dataset_id: string;
  mode: BenchmarkMode;
  require_all_agents?: boolean;
  max_retrieval_results?: number;
}

export interface CompareBenchmarkPayload {
  dataset_id: string;
  require_all_agents?: boolean;
  max_retrieval_results?: number;
}

export interface ListRunsParams {
  mode?: BenchmarkMode | "";
  status?: BenchmarkStatus | "";
  datasetId?: string;
  limit?: number;
  offset?: number;
}

export function listBenchmarkRuns(
  params: ListRunsParams = {},
  signal?: AbortSignal
): Promise<ApiListResponse<BenchmarkRecord>> {
  const qs = new URLSearchParams();
  if (params.mode) qs.set("mode", params.mode);
  if (params.status) qs.set("status", params.status);
  if (params.datasetId?.trim()) qs.set("dataset_id", params.datasetId.trim());
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return apiRequest<ApiListResponse<BenchmarkRecord>>(
    query ? `${BASE}/runs?${query}` : `${BASE}/runs`,
    { signal }
  );
}

export function createBenchmarkRun(
  payload: RunBenchmarkPayload
): Promise<BenchmarkRecord> {
  return apiRequest<BenchmarkRecord>(`${BASE}/runs`, {
    method: "POST",
    body: payload,
    timeoutMs: 60_000,
  });
}

export function createBenchmarkComparison(
  payload: CompareBenchmarkPayload
): Promise<BenchmarkCompareResponse> {
  return apiRequest<BenchmarkCompareResponse>(`${BASE}/compare`, {
    method: "POST",
    body: payload,
    timeoutMs: 60_000,
  });
}

export function getBenchmarkRun(
  runId: string,
  signal?: AbortSignal
): Promise<BenchmarkRecord> {
  return apiRequest<BenchmarkRecord>(
    `${BASE}/runs/${encodeURIComponent(runId)}`,
    { signal }
  );
}

export function getBenchmarkRunResults(
  runId: string,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal
): Promise<BenchmarkResultsResponse> {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return apiRequest<BenchmarkResultsResponse>(
    query
      ? `${BASE}/runs/${encodeURIComponent(runId)}/results?${query}`
      : `${BASE}/runs/${encodeURIComponent(runId)}/results`,
    { signal }
  );
}

export function getBenchmarkExperiment(
  experimentId: string,
  signal?: AbortSignal
): Promise<BenchmarkCompareResponse> {
  return apiRequest<BenchmarkCompareResponse>(
    `${BASE}/experiments/${encodeURIComponent(experimentId)}`,
    { signal }
  );
}
