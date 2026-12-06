import { APP_CONFIG } from "@/lib/constants";
import { apiRequest } from "@/lib/api-client";
import type { ApiListResponse, AuditDetailResponse } from "@/types/api";
import type { AuditRecord, RecommendedAction } from "@/types/contracts";

const BASE = `${APP_CONFIG.apiPrefix}/audits`;

export interface ListAuditsParams {
  ruleVersion?: string;
  recommendation?: RecommendedAction | "";
  createdFrom?: string;
  createdTo?: string;
  limit?: number;
  offset?: number;
}

export function listAudits(
  params: ListAuditsParams = {},
  signal?: AbortSignal
): Promise<ApiListResponse<AuditRecord>> {
  const qs = new URLSearchParams();
  if (params.ruleVersion?.trim())
    qs.set("rule_version", params.ruleVersion.trim());
  if (params.recommendation) qs.set("recommendation", params.recommendation);
  if (params.createdFrom?.trim())
    qs.set("created_from", params.createdFrom.trim());
  if (params.createdTo?.trim()) qs.set("created_to", params.createdTo.trim());
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return apiRequest<ApiListResponse<AuditRecord>>(
    query ? `${BASE}?${query}` : BASE,
    { signal }
  );
}

export function getAudit(
  traceId: string,
  signal?: AbortSignal
): Promise<AuditRecord> {
  return apiRequest<AuditRecord>(`${BASE}/${encodeURIComponent(traceId)}`, {
    signal,
  });
}

export function getAuditDetail(
  traceId: string,
  signal?: AbortSignal
): Promise<AuditDetailResponse> {
  return apiRequest<AuditDetailResponse>(
    `${BASE}/${encodeURIComponent(traceId)}/detail`,
    { signal }
  );
}
