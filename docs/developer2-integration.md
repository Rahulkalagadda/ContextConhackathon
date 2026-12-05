# Developer 2 Independent Integration Guide

This guide describes how Developer 2 can build and test Phase 2 domain agents, Meko shared memory, correlation, scoring, and benchmark services independently of Developer 1's runtime.

## 1. Contract Stability Guarantees

- **Contract Source of Truth:** `/contracts/*.schema.json`
- **Python Models:** `backend/app/schemas/contracts.py` (contains zero business logic and zero service imports).
- **TypeScript Types:** `frontend/types/contracts.ts`
- All five contract models set `extra="forbid"` (`additionalProperties: false`). Do not add undocumented top-level keys to payloads returned to the Phase 1 API or frontend.

## 2. Independent Local Development

- Developer 1's backend runs on port `8001`; Developer 1's frontend runs on port `3001`.
- Developer 2 should develop new modules on separate ports (for example `8002`) or separate services/packages without importing or mutating Developer 1's fixture repository logic until Phase 2 integration.
- Validate any synthetic events, agent signals, investigations, audit traces, or benchmark results produced by Developer 2 against `/contracts/*.schema.json` using `jsonschema` or the frozen Pydantic models in `app.schemas.contracts`.

## 3. API Integration Contract (`/api/v1`)

The frontend expects `GET` list endpoints to return:

```json
{
  "items": [],
  "total": 0,
  "source": "string",
  "api_version": "v1"
}
```

And `GET /health` to return:

```json
{
  "status": "ok",
  "service": "SentinelX Backend",
  "version": "0.1.0",
  "environment": "development",
  "database": { "status": "connected", "driver": "sqlite" },
  "meko_integration": { "enabled": false, "required": false, "status": "disabled_phase1" },
  "timestamp": "2026-12-05T08:15:00Z"
}
```

## 4. Shared Memory Namespaces

When Meko integration is introduced in Phase 2, keep memory categories aligned with the two frozen `MemoryNamespace` values:
- `SentinelX-Raw-Signals`
- `SentinelX-Confirmed-Patterns`

Refer to `backend/fixtures/memory_entries.json` for representative entry metadata used by the Phase 1 Memory Explorer UI.
