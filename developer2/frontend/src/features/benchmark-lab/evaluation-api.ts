import { APP_CONFIG } from "@/lib/constants";
import { apiDownloadText, apiRequest } from "@/lib/api-client";
import type {
  ApiListResponse,
  EvaluateExperimentRequest,
  EvaluationDatasetListResponse,
  EvaluationReportPayload,
} from "@/types/api";

const BASE = `${APP_CONFIG.apiPrefix}/benchmarks`;

export function listCanonicalEvaluationDatasets(
  signal?: AbortSignal
): Promise<EvaluationDatasetListResponse> {
  return apiRequest<EvaluationDatasetListResponse>(
    `${BASE}/evaluation-datasets`,
    { signal }
  );
}

export function evaluateExperiment(
  experimentId: string,
  payload: EvaluateExperimentRequest = {}
): Promise<EvaluationReportPayload> {
  return apiRequest<EvaluationReportPayload>(
    `${BASE}/experiments/${encodeURIComponent(experimentId)}/evaluate`,
    {
      method: "POST",
      body: payload,
      timeoutMs: 60_000,
    }
  );
}

export function getExperimentEvaluation(
  experimentId: string,
  signal?: AbortSignal
): Promise<EvaluationReportPayload> {
  return apiRequest<EvaluationReportPayload>(
    `${BASE}/experiments/${encodeURIComponent(experimentId)}/evaluation`,
    { signal }
  );
}

export function listEvaluationReports(
  params: {
    experimentId?: string;
    datasetId?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<ApiListResponse<EvaluationReportPayload>> {
  const qs = new URLSearchParams();
  if (params.experimentId?.trim())
    qs.set("experiment_id", params.experimentId.trim());
  if (params.datasetId?.trim()) qs.set("dataset_id", params.datasetId.trim());
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return apiRequest<ApiListResponse<EvaluationReportPayload>>(
    query ? `${BASE}/evaluations?${query}` : `${BASE}/evaluations`,
    { signal }
  );
}

export function getEvaluationReport(
  reportId: string,
  signal?: AbortSignal
): Promise<EvaluationReportPayload> {
  return apiRequest<EvaluationReportPayload>(
    `${BASE}/evaluations/${encodeURIComponent(reportId)}`,
    { signal }
  );
}

export async function exportEvaluationReport(
  reportId: string,
  format: "json" | "csv" | "markdown"
): Promise<{ content: string; filename: string; contentType: string }> {
  const res = await apiDownloadText(
    `${BASE}/evaluations/${encodeURIComponent(reportId)}/export?format=${format}`
  );
  const ext = format === "markdown" ? "md" : format;
  return {
    content: res.content,
    filename: res.filename || `${reportId}.${ext}`,
    contentType: res.contentType,
  };
}
