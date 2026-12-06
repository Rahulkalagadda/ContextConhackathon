import { APP_CONFIG } from "./constants";
import type { ApiErrorEnvelope, HealthResponse } from "@/types/api";

export class ApiClientError extends Error {
  status: number | null;
  errorCode: string;
  requestId: string | null;
  url: string;

  constructor(
    message: string,
    url: string,
    status: number | null = null,
    errorCode = "network_error",
    requestId: string | null = null
  ) {
    super(message);
    this.name = "ApiClientError";
    this.url = url;
    this.status = status;
    this.errorCode = errorCode;
    this.requestId = requestId;
  }
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT";
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
}

function buildUrl(path: string): string {
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${APP_CONFIG.apiBaseUrl}${normalized}`;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const { method = "GET", body, signal, timeoutMs = 15000 } = options;
  const url = buildUrl(path);
  const controller = new AbortController();

  const onAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) {
      controller.abort();
    } else {
      signal.addEventListener("abort", onAbort, { once: true });
    }
  }

  const timer = setTimeout(() => controller.abort(), timeoutMs);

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
      let detail = `HTTP ${response.status} from ${path}`;
      let errorCode = "http_error";
      let requestId: string | null = response.headers.get("X-Request-ID");

      try {
        const errPayload = (await response.json()) as Partial<ApiErrorEnvelope>;
        if (errPayload.detail) detail = errPayload.detail;
        if (errPayload.error_code) errorCode = errPayload.error_code;
        if (errPayload.request_id) requestId = errPayload.request_id;
      } catch {
        // Non-JSON error response; keep status message.
      }

      throw new ApiClientError(detail, url, response.status, errorCode, requestId);
    }

    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    if (error instanceof Error && error.name === "AbortError") {
      throw new ApiClientError(
        `Request cancelled or timed out reaching ${url}`,
        url,
        null,
        "timeout_or_aborted"
      );
    }
    throw new ApiClientError(
      error instanceof Error
        ? `Backend unreachable (${error.message})`
        : "Backend unreachable",
      url,
      null,
      "network_error"
    );
  } finally {
    clearTimeout(timer);
    if (signal) {
      signal.removeEventListener("abort", onAbort);
    }
  }
}

export async function apiDownloadText(
  path: string,
  options: { signal?: AbortSignal } = {}
): Promise<{ content: string; filename: string | null; contentType: string }> {
  const url = buildUrl(path);
  const response = await fetch(url, {
    method: "GET",
    signal: options.signal,
    cache: "no-store",
  });
  if (!response.ok) {
    let detail = `Export failed with HTTP ${response.status}`;
    try {
      const err = (await response.json()) as Partial<ApiErrorEnvelope>;
      if (err.detail) detail = err.detail;
    } catch {
      // Ignore parse error
    }
    throw new ApiClientError(detail, url, response.status, "export_error");
  }
  const disposition = response.headers.get("Content-Disposition") || "";
  const match = /filename="?([^"]+)"?/i.exec(disposition);
  const contentType = response.headers.get("Content-Type") || "text/plain";
  const content = await response.text();
  return { content, filename: match?.[1] ?? null, contentType };
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health", { signal, timeoutMs: 5000 });
}
