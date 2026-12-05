/**
 * Frontend runtime configuration derived from NEXT_PUBLIC_* environment variables.
 */

export const APP_CONFIG = {
  apiBaseUrl: (
    process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8001"
  ).replace(/\/+$/, ""),
  appEnv: process.env.NEXT_PUBLIC_APP_ENV || "development",
  phaseLabel: process.env.NEXT_PUBLIC_PHASE || "phase1-foundation",
  dev2ApiBaseUrl: process.env.NEXT_PUBLIC_DEV2_API_BASE_URL || "",
} as const;
