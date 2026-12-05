# SentinelX — Account-Takeover Prevention Platform (Phase 1: Dev 1 Foundation)

**SentinelX** is a multi-agent account-takeover (ATO) prevention platform built for the ContextCon hackathon.  
This repository currently contains **Developer 1 — Phase 1: Foundation & Shared Contracts**, establishing a runnable FastAPI backend, Next.js Command Centre shell, frozen JSON/Pydantic/TypeScript contracts, local SQLite persistence, and synthetic fixture datasets so Developer 1 and Developer 2 can build independently in parallel.

---

## 1. Project Overview

SentinelX is designed around four domain agents (**Login Agent**, **Device Agent**, **Transaction Agent**, **Support Agent**) that emit structured risk signals, correlate them into account investigations, record explainable decision audit traces, and benchmark detection performance (`no_memory` vs `shared_memory`).

**Phase 1 Goal:** Establish clean, frozen contracts, runnable independent services, local persistence, and UI navigation without prematurely implementing domain-agent inference, scoring rules, correlation engines, benchmark runners, or Meko credentials.

---

## 2. Architecture Overview

- **Backend (Port `8001`):** FastAPI + Pydantic v2 + SQLAlchemy + SQLite (`sentinelx_dev1.db`).
  - Loads configuration from environment variables (`.env` / `backend/.env`).
  - Emits single-line structured JSON logs with `X-Request-ID` request correlation.
  - Exposes `/health` and versioned `/api/v1/*` read endpoints backed by a generic `SQLiteContractRepository`.
  - Runs completely offline from external services (no Meko credentials required).
- **Frontend (Port `3001`):** Next.js 16 (App Router) + React 19 + TypeScript + Tailwind CSS v4.
  - Provides a responsive Command Centre shell with live `/health` status monitoring, loading/error/empty states, and offline fixture preview fallback.
- **Shared Contracts (`/contracts/`):** Canonical Draft 2020-12 JSON Schemas matched 1:1 with Pydantic models (`backend/app/schemas/contracts.py`) and TypeScript interfaces (`frontend/types/contracts.ts`), enforced by automated parity tests.

---

## 3. Repository Structure

```text
ContextConhackathon/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes/
│   │   │       ├── health.py      # GET /health
│   │   │       └── v1.py          # GET /api/v1/{events,signals,investigations,audits,benchmarks,memory}
│   │   ├── core/
│   │   │   ├── config.py          # Environment-backed Pydantic Settings
│   │   │   ├── database.py        # SQLite engine, sessions, connectivity checks
│   │   │   └── logging.py         # Structured JSON logging formatter
│   │   ├── models/
│   │   │   └── entities.py        # SQLAlchemy ORM models
│   │   ├── repositories/
│   │   │   └── contracts.py       # Protocol + SQLiteContractRepository abstraction
│   │   ├── schemas/
│   │   │   ├── contracts.py       # Frozen Pydantic v2 contract models
│   │   │   └── responses.py       # Health, Error, and API list envelopes
│   │   ├── services/
│   │   │   └── seed.py            # Fixture validation & idempotent SQLite seeding
│   │   ├── main.py                # FastAPI entrypoint, CORS, middleware, error handlers
│   │   └── seed.py                # CLI seed script (`python -m app.seed`)
│   ├── fixtures/
│   │   ├── events.json
│   │   ├── signals.json
│   │   ├── investigations.json
│   │   ├── audits.json
│   │   ├── benchmarks.json
│   │   └── memory_entries.json
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_api_and_persistence.py
│   │   └── test_contracts.py
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── page.tsx               # / — Command Centre
│   │   ├── agents/page.tsx        # /agents — Agent Intelligence (Static cards)
│   │   ├── memory/page.tsx        # /memory — Memory Explorer (Fixture categories)
│   │   ├── investigations/page.tsx# /investigations — Investigation Workspace placeholder
│   │   ├── audit/page.tsx         # /audit — Decision Audit placeholder
│   │   ├── benchmarks/page.tsx    # /benchmarks — Benchmark Lab placeholder
│   │   ├── globals.css
│   │   └── layout.tsx
│   ├── components/                # AppShell, PageHeader, PhaseNoticeBanner, StatCard, StatePanels, StatusBadge
│   ├── lib/                       # api.ts, config.ts, fixtures.ts, format.ts, useApiResource.ts
│   ├── types/contracts.ts         # Frozen TypeScript interfaces & enum unions
│   └── package.json
├── contracts/
│   ├── event.schema.json
│   ├── signal.schema.json
│   ├── investigation.schema.json
│   ├── audit.schema.json
│   └── benchmark.schema.json
├── docs/
│   ├── contracts.md
│   └── developer2-integration.md
├── .env.example
├── .gitignore
└── README.md
```

---

## 4. Technology Stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.12+, FastAPI, Pydantic v2, Pydantic Settings, SQLAlchemy 2, SQLite, Uvicorn |
| Backend Quality | `pytest`, `httpx`, `jsonschema`, `ruff` |
| Frontend | Next.js 16 (App Router), React 19, TypeScript 5, Tailwind CSS 4, `lucide-react` |
| Frontend Quality | TypeScript (`tsc --noEmit`), ESLint (`eslint-config-next`) |
| Contracts | JSON Schema Draft 2020-12 + Pydantic v2 + TypeScript strict interfaces |

---

## 5. Backend Setup Instructions (Port `8001`)

From the repository root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run the backend API server on port `8001`:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

Or run via module entrypoint:

```powershell
python -m app.main
```

Swagger / OpenAPI documentation is available at:
- Swagger UI: `http://127.0.0.1:8001/docs`
- OpenAPI JSON: `http://127.0.0.1:8001/openapi.json`

Run backend tests and lint checks:

```powershell
ruff check app tests
pytest
```

---

## 6. Frontend Setup Instructions (Port `3001`)

The frontend starts and renders independently even if the backend is offline.

```powershell
cd frontend
npm install
npm run dev
```

This starts Next.js on `http://localhost:3001`.

Production verification commands:

```powershell
npm run typecheck
npm run lint
npm run build
npm run start
```

---

## 7. Environment Variables

Copy values from `.env.example` into `.env` (repo root or `backend/.env`) and `frontend/.env.local` if customizing defaults. Never commit real credentials or tokens.

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | `SentinelX` | Service display name |
| `APP_ENV` | `development` | Environment label |
| `APP_VERSION` | `0.1.0` | API version exposed in `/health` |
| `API_V1_PREFIX` | `/api/v1` | Versioned API prefix |
| `BACKEND_HOST` | `127.0.0.1` | Uvicorn bind address |
| `BACKEND_PORT` | `8001` | Developer 1 backend port |
| `DATABASE_URL` | `sqlite:///./sentinelx_dev1.db` | Local SQLite database connection |
| `CORS_ORIGINS` | `http://localhost:3001,http://127.0.0.1:3001` | Allowed frontend CORS origins |
| `LOG_LEVEL` | `INFO` | Structured JSON log level |
| `AUTO_SEED_FIXTURES` | `true` | Auto-seed empty SQLite tables on startup |
| `MEKO_ENABLED` | `false` | Phase 2 flag (not required in Phase 1) |
| `MEKO_BASE_URL` | `""` | Phase 2 placeholder |
| `MEKO_API_KEY` | `""` | Phase 2 placeholder (leave blank in git) |
| `NEXT_PUBLIC_API_BASE_URL` | `http://127.0.0.1:8001` | Backend URL used by Next.js client |
| `NEXT_PUBLIC_APP_ENV` | `development` | Environment badge in shell header |
| `NEXT_PUBLIC_PHASE` | `phase1-foundation` | Active phase indicator |
| `NEXT_PUBLIC_DEV2_API_BASE_URL` | `""` | Optional Developer 2 service endpoint for Phase 2 |

---

## 8. Local Fixture and Seed Instructions

All fixture files live in `backend/fixtures/` and use synthetic placeholder identifiers (`*_fixture_*`, RFC 5737 documentation IPs):

- `events.json` (5 synthetic events)
- `signals.json` (4 synthetic signals)
- `investigations.json` (3 synthetic investigations)
- `audits.json` (2 synthetic audit traces)
- `benchmarks.json` (3 synthetic benchmark runs)
- `memory_entries.json` (Phase 1 fixtures for `SentinelX-Raw-Signals` and `SentinelX-Confirmed-Patterns`)

On startup, if `AUTO_SEED_FIXTURES=true` and database tables are empty, FastAPI validates and seeds all five contract tables automatically.  
To explicitly seed or refresh fixtures into `sentinelx_dev1.db`:

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.seed
```

---

## 9. API Endpoint Documentation

All list endpoints return a consistent envelope:

```json
{
  "items": [...],
  "total": 5,
  "source": "sqlite_fixture_store",
  "api_version": "v1"
}
```

| Method & Path | Query Params | Purpose |
|---|---|---|
| `GET /health` | — | Backend responsiveness, SQLite connectivity, Meko Phase 1 status |
| `GET /api/v1/events` | `account_id` (optional) | List fixture `Event` records |
| `GET /api/v1/signals` | `account_id` (optional) | List fixture `Signal` records |
| `GET /api/v1/investigations` | `account_id` (optional) | List fixture `Investigation` records |
| `GET /api/v1/audits` | — | List fixture `Audit` decision traces |
| `GET /api/v1/benchmarks` | — | List fixture `Benchmark` runs |
| `GET /api/v1/memory` | — | List Phase 1 `SentinelX-Raw-Signals` and `SentinelX-Confirmed-Patterns` fixture entries |

---

## 10. Contract Definitions

All contracts strictly enforce **UTC ISO-8601 timestamps ending in `Z`**, explicit enum values, and forbid undocumented top-level keys. Full field tables and JSON Schema links are documented in [`docs/contracts.md`](docs/contracts.md).

Summary of the 5 frozen contracts:
1. **`Event`** (`contracts/event.schema.json`): `event_id`, `account_id`, `event_type`, `event_timestamp`, `channel`, `device_id?`, `ip_address?`, `attributes`.
2. **`Signal`** (`contracts/signal.schema.json`): `signal_id`, `agent_id`, `account_id`, `event_id`, `signal_type`, `severity`, `confidence`, `observed_at`, `evidence[]`, `related_entities[]`, `recommended_action`.
3. **`Investigation`** (`contracts/investigation.schema.json`): `investigation_id`, `account_id`, `risk_score`, `risk_band`, `status`, `timeline[]`, `recommendation`.
4. **`Audit`** (`contracts/audit.schema.json`): `trace_id`, `event_ids[]`, `signal_ids[]`, `memory_refs[]`, `score_components{}`, `rule_version`, `recommendation`, `created_at`.
5. **`Benchmark`** (`contracts/benchmark.schema.json`): `run_id`, `mode` (`no_memory` | `shared_memory`), `status`, `metrics{}`, `progress`, `report_url?`.

---

## 11. Current Implementation Status

### Implemented in Phase 1
- Frozen contracts across JSON Schema, Pydantic v2, and TypeScript with automated parity tests
- FastAPI backend on port `8001` with env configuration, structured JSON logging, global error envelopes, and CORS for port `3001`
- SQLite persistence via SQLAlchemy + generic `SQLiteContractRepository` + idempotent `app.seed`
- Required `/health` and `/api/v1/*` fixture read endpoints + Swagger/OpenAPI docs
- Next.js Command Centre shell on port `3001` with responsive sidebar, backend status indicator, loading/error/empty states, offline snapshot fallback, and all 6 required pages (`/`, `/agents`, `/memory`, `/investigations`, `/audit`, `/benchmarks`)

### Deliberately Deferred to Phase 2
- Domain agent evaluation logic (`Login Agent`, `Device Agent`, `Transaction Agent`, `Support Agent`)
- Meko shared-memory client integration (`SentinelX-Raw-Signals` writes & `SentinelX-Confirmed-Patterns` retrieval)
- Cross-signal correlation engine and composite risk scoring engine
- Interactive analyst triage actions on `/investigations` and audit replay on `/audit`
- Automated `no_memory` vs `shared_memory` benchmark execution engine

---

## 12. Instructions for Developer 2 (Independent Integration)

See [`docs/developer2-integration.md`](docs/developer2-integration.md) for full integration guidelines. Key rules:
- Treat `/contracts/*.schema.json`, `backend/app/schemas/contracts.py`, and `frontend/types/contracts.ts` as frozen Phase 1 interface boundaries.
- Do not modify Phase 1 contract field names or enum values without coordinating a versioned contract bump.
- Run your backend/agent services independently on a separate port and validate emitted `Event`, `Signal`, `Investigation`, `Audit`, and `Benchmark` payloads against `/contracts/*.schema.json`.
- Developer 1's frontend and backend require zero runtime dependency on Developer 2's code or Meko credentials during Phase 1.
#   C o n t e x t C o n h a c k a t h o n  
 