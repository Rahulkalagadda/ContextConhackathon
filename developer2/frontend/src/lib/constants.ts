export const APP_CONFIG = {
  apiBaseUrl: (
    import.meta.env.VITE_API_BASE_URL || "http://localhost:8002"
  ).replace(/\/+$/, ""),
  apiPrefix: "/api/v1",
  frontendPort: 3002,
} as const;

export const INVESTIGATION_STATUSES = [
  "open",
  "monitoring",
  "escalated",
  "resolved",
  "dismissed",
] as const;

export const RISK_BANDS = ["low", "medium", "high", "critical"] as const;

export const RECOMMENDED_ACTIONS = [
  "allow",
  "monitor",
  "step_up_mfa",
  "temporary_lock",
  "escalate_review",
] as const;
