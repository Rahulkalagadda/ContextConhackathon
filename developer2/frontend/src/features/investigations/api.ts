import { APP_CONFIG } from "@/lib/constants";
import { apiRequest } from "@/lib/api-client";
import type {
  ApiListResponse,
  InvestigationDetailResponse,
} from "@/types/api";
import type {
  InvestigationRecord,
  InvestigationStatus,
  RiskBand,
} from "@/types/contracts";

const BASE = `${APP_CONFIG.apiPrefix}/investigations`;

export interface ListInvestigationsParams {
  accountId?: string;
  status?: InvestigationStatus | "";
  riskBand?: RiskBand | "";
  limit?: number;
  offset?: number;
}

export function listInvestigations(
  params: ListInvestigationsParams = {},
  signal?: AbortSignal
): Promise<ApiListResponse<InvestigationRecord>> {
  const qs = new URLSearchParams();
  if (params.accountId?.trim()) qs.set("account_id", params.accountId.trim());
  if (params.status) qs.set("status", params.status);
  if (params.riskBand) qs.set("risk_band", params.riskBand);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return apiRequest<ApiListResponse<InvestigationRecord>>(
    query ? `${BASE}?${query}` : BASE,
    { signal }
  );
}

export function getInvestigation(
  investigationId: string,
  signal?: AbortSignal
): Promise<InvestigationRecord> {
  return apiRequest<InvestigationRecord>(
    `${BASE}/${encodeURIComponent(investigationId)}`,
    { signal }
  );
}

export function getInvestigationDetail(
  investigationId: string,
  signal?: AbortSignal
): Promise<InvestigationDetailResponse> {
  return apiRequest<InvestigationDetailResponse>(
    `${BASE}/${encodeURIComponent(investigationId)}/detail`,
    { signal }
  );
}

export function replaceInvestigation(
  investigationId: string,
  payload: InvestigationRecord
): Promise<InvestigationRecord> {
  return apiRequest<InvestigationRecord>(
    `${BASE}/${encodeURIComponent(investigationId)}`,
    {
      method: "PUT",
      body: payload,
    }
  );
}
