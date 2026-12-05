# Developer 2 Independent Integration Guide

This guide describes how Developer 2 can build and test Transaction Agent, Support Agent, Investigation Workspace, Decision Audit, and Benchmark Lab independently of Developer 1's runtime.

## 1. Contract Stability Guarantees

- **Frozen Phase 1 Contracts:** `/contracts/*.schema.json`, `backend/app/schemas/contracts.py`, and `frontend/types/contracts.ts`.
- **Phase 2 Developer 1 Intelligence Schemas:** `backend/app/schemas/intelligence.py` and `frontend/types/intelligence.ts` extend the foundation without altering any frozen Phase 1 contract fields.
- All five frozen Phase 1 models enforce `extra="forbid"` (`additionalProperties: false`).

## 2. Independent Local Development

- Developer 1 backend runs on port `8001`; Developer 1 frontend runs on port `3001`.
- Developer 2 runs independent services on separate ports (e.g. `8002`) without importing Developer 1's internal agent/scoring services at runtime.
- Developer 1 exposes `Transaction Agent` and `Support Agent` only as static `placeholder_dev2` cards in `/agents` and `/api/v1/agents`, leaving `/investigations`, `/audit`, and `/benchmarks` as placeholders for Developer 2 integration.

## 3. Consuming Developer 1 Collective Memory & Scoring APIs

When integrating in Phase 2/3, Developer 2 can optionally consume Developer 1 endpoints over HTTP:
- Search confirmed patterns: `GET /api/v1/memory/confirmed-patterns`
- Search provisional raw signals: `GET /api/v1/memory/raw-signals`
- Write provisional raw signal observations: `POST /api/v1/memory/raw-signals`
- Evaluate correlation / verification / deterministic risk: `POST /api/v1/correlation/analyze`, `POST /api/v1/verification/verify`, `POST /api/v1/risk/score`

## 4. Shared Memory Datapacks

- `SentinelX-Raw-Signals` (`status: "provisional"`): provisional observations from domain agents. Never treat entries here as confirmed attack patterns.
- `SentinelX-Confirmed-Patterns` (`status: "verified"`): verified patterns only, always carrying `source_signal_ids`, `source_event_ids`, `verification_method`, and `provenance`.
