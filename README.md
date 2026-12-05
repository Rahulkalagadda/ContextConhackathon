# SentinelX — Account-Takeover Prevention Platform (Developer 1: Phase 1 & Phase 2)

**SentinelX** is a multi-agent account-takeover (ATO) prevention platform built for the ContextCon hackathon.  
This branch (`feature/dev1-foundation`) implements Developer 1's complete **Phase 1 Foundation** and **Phase 2 Memory Intelligence & Fraud Detection** vertical while preserving clean boundaries for Developer 2.

---

## 1. Phase 2 Architecture Overview

Developer 1's vertical provides an end-to-end deterministic fraud-detection and collective-memory pipeline:

```text
  Canonical Events
        │
        ├──► Login Agent ──┐
        │                  ├──► Signal Contracts ──► SentinelX-Raw-Signals (Provisional)
        └──► Device Agent ─┘            │
                                        ▼
                               Correlation Engine (account / device / IP / time window / pattern match)
                                        │
                                        ▼
                               Verification Service (verified | provisional | rejected | insufficient_evidence)
                                        │
                        [verified only] ▼
                     SentinelX-Confirmed-Patterns (Verified + Provenance)
                                        │
                                        ▼
                        Deterministic Risk Scoring Engine (0-100, bands, reason codes, sentinelx-risk-v2.0)
                                        │
                                        ▼
                        FastAPI `/api/v1/*` ──► Next.js Command Centre / Agents / Memory Explorer
```

### Developer Ownership Boundaries
- **Developer 1 (Implemented Here):** Collective memory adapter abstraction (`MockMemoryAdapter` & isolated `MekoMemoryAdapter`), `Login Agent`, `Device Agent`, `CorrelationEngine`, `VerificationService`, `RiskScoringEngine`, intelligence APIs, and Command Centre / Agent Intelligence / Memory Explorer UI.
- **Developer 2 (Independent):** `Transaction Agent`, `Support Agent`, synthetic transaction/support scenarios, benchmark/evaluation engine, and interactive `/investigations` & `/audit` analyst workflows. Developer 1 never imports Developer 2 code or requires Developer 2's backend at runtime.

---

## 2. Agent Responsibilities

### Login Agent (`backend/app/agents/login_agent.py`)
Deterministic evaluator for `login_attempt` telemetry with configurable thresholds (`LoginAgentConfig`):
1. `multiple_failed_login_attempts` — `>= LOGIN_FAILED_THRESHOLD` (default `3`) failed logins within `LOGIN_FAILED_WINDOW_MINUTES` (default `15`).
2. `login_success_after_failures` — successful login following `>= 3` failed attempts in the window.
3. `login_unfamiliar_ip` — new IP relative to established account history (low-severity `monitor`; never treats a new IP alone as malicious).
4. `login_unfamiliar_device` — new device relative to established account history (low-severity `monitor`).
5. `login_geo_inconsistency` — country shift within `LOGIN_GEO_WINDOW_MINUTES` (default `120`) **only** when both events provide explicit reliable location (`location_reliable !== false`). Never invents geolocation.
6. `login_unusual_hour` — login outside established historical UTC hours (requires `>= 4` baseline logins).

### Device Agent (`backend/app/agents/device_agent.py`)
Deterministic evaluator for device fingerprints and cross-account sharing (`DeviceAgentConfig`):
1. `device_first_seen` — first-seen device for an account (low-severity `monitor`, explicitly non-malicious alone).
2. `device_fingerprint_mismatch` — fingerprint drift on an existing `device_id`.
3. `device_multi_account_reuse` — device observed across `>= DEVICE_MULTI_ACCOUNT_THRESHOLD` (default `2`) accounts.
4. `device_suspicious_reuse` — device linked to prior `high`/`critical` signals.
5. `rapid_device_switching` — `>= DEVICE_RAPID_CHANGE_THRESHOLD` (default `2`) `device_change` events or `>= 3` distinct devices within `DEVICE_RAPID_CHANGE_WINDOW_MINUTES` (default `30`).
6. `device_confirmed_pattern_match` — device identifier present in `SentinelX-Confirmed-Patterns`.

### Transaction & Support Agents (Developer 2 Placeholders)
Displayed in `/agents` and `/api/v1/agents` as non-operational `placeholder_dev2` entries backed strictly by static fixtures.

---

## 3. Collective Memory Architecture & Datapacks

Implemented in `backend/app/memory/`:
- **Interface (`adapter.py`):** `MemoryAdapter` abstract base class defining `search_raw_signals`, `write_raw_signal`, `search_confirmed_patterns`, `write_confirmed_pattern`, and `health_check`.
- **Mock Adapter (`mock_adapter.py`):** SQLite-backed (and in-memory testable) implementation active whenever `MEMORY_PROVIDER=mock` or when Meko credentials/SDK are absent (`MEMORY_FALLBACK_TO_MOCK=true`).
- **Meko Adapter (`meko_adapter.py`):** Isolated behind `MemoryAdapter`. Checks for the `meko` SDK package, `MEKO_BASE_URL`, and `MEKO_API_KEY`. Never fabricates Meko HTTP endpoints or hardcodes secrets.

### Raw Signals vs Confirmed Patterns
| Aspect | `SentinelX-Raw-Signals` | `SentinelX-Confirmed-Patterns` |
|---|---|---|
| Status | `provisional` | `verified` |
| Purpose | Stores provisional agent observations | Stores explicitly verified attack patterns |
| Required Provenance | `signal_id`, `source_event_ids`, `evidence`, `related_entities` | `pattern_id`, `verification_method`, `provenance` (`rule_version`, `reason_codes`, `verified_by`, `verified_at`), `source_signal_ids`, `source_event_ids` |
| Governance | Sensitive keys (`password`, `api_key`, `token`, etc.) rejected at schema level | Never auto-promoted from raw signals; only created by `VerificationService` or validated verified provenance |

### Missing Requirements for Live Meko Integration
To enable live `MEMORY_PROVIDER=meko` mode later:
1. Install the official `meko` Python SDK package (not installed in this environment).
2. Configure `MEKO_BASE_URL` and `MEKO_API_KEY` in `.env` (never committed to Git).
3. Wire the verified Meko SDK search/write transport calls inside `backend/app/memory/meko_adapter.py` matching the two datapacks (`SentinelX-Raw-Signals` and `SentinelX-Confirmed-Patterns`).

---

## 4. Correlation, Verification & Risk Scoring Logic

### Signal Correlation (`backend/app/services/correlation.py`)
- Groups unique signals deterministically within `CORRELATION_WINDOW_MINUTES` (default `60`) across:
  - `same_account`
  - `same_device`
  - `same_ip`
  - `shared_related_entity`
  - `confirmed_pattern_match`
- Unrelated signals occurring close in time with no shared identifiers remain in `uncorrelated_signal_ids`.
- Output candidates always start with `verification_status: "unverified"` and preserve all `source_signal_ids`, `source_event_ids`, and `correlation_reasons`.

### Verification Service (`backend/app/services/verification.py`)
Pure deterministic verification rules (`sentinelx-verify-v2.0`) returning one of four explicit outcomes:
- **`verified`**: Satisfies multi-agent high/critical corroboration (`>= 2` agents, mean confidence `>= 0.70`), confirmed-pattern corroboration (`confidence >= 0.65`), or critical multi-factor attack chain (`confidence >= 0.72`). Creates a single idempotent `ConfirmedPatternMemoryRecord` with full provenance while leaving original `SentinelX-Raw-Signals` records `provisional`.
- **`provisional`**: Correlated signals below verification threshold (no confirmed pattern created).
- **`rejected`**: Low-confidence benign novelty only (e.g., standalone unfamiliar IP/device with `confidence < 0.50` -> `BENIGN_NOVELTY_ONLY`; no confirmed pattern created).
- **`insufficient_evidence`**: Single uncorroborated signal or empty source signals (no confirmed pattern created).

### Deterministic Risk Scoring (`backend/app/services/risk_scoring.py`)
Versioned pure scoring formula (`RULE_VERSION = "sentinelx-risk-v2.0"`):
- Deduplicates signals by `signal_id` and `(signal_type, event_id)` and keeps the max weighted contribution (`weight * confidence`) per reason code so duplicate signals never inflate risk.
- **Configured Weights:**
  - `login_success_after_failures` -> `SUCCESS_AFTER_FAILED_LOGINS` (`28.0`)
  - `device_suspicious_reuse` -> `DEVICE_SUSPICIOUS_REUSE` (`28.0`)
  - `device_fingerprint_mismatch` -> `DEVICE_FINGERPRINT_CHANGE` (`26.0`)
  - `device_multi_account_reuse` -> `DEVICE_REUSE_ACROSS_ACCOUNTS` (`26.0`)
  - `login_geo_inconsistency` -> `IMPOSSIBLE_TRAVEL` (`24.0`)
  - `multiple_failed_login_attempts` -> `MULTIPLE_FAILED_LOGINS` (`22.0`)
  - `rapid_device_switching` -> `RAPID_DEVICE_CHANGES` (`22.0`)
  - `device_confirmed_pattern_match` / `confirmed_patterns` -> `MATCHED_CONFIRMED_PATTERN` (`30.0` / `22.0 * confidence`)
  - `device_first_seen` / `login_unfamiliar_device` -> `UNFAMILIAR_DEVICE` (`10.0`)
  - `login_unfamiliar_ip` -> `UNFAMILIAR_IP_LOGIN` (`8.0`)
  - `login_unusual_hour` -> `UNUSUAL_LOGIN_HOUR` (`8.0`)
  - `SHARED_SUSPICIOUS_IP` (`+10.0` when `same_ip` correlates `>= 2` signals)
  - `MULTI_AGENT_CORROBORATION` (`+10.0` when `>= 2` agents emit non-trivial signals)
- **Total Score:** Clamped to `[0.0, 100.0]`:
  - `0 – 24.99`: `low` (`allow` / `monitor`)
  - `25 – 49.99`: `medium` (`monitor` / `step_up_mfa`)
  - `50 – 74.99`: `high` (`step_up_mfa`)
  - `75 – 100`: `critical` (`escalate_review` / `temporary_lock`)

---

## 5. API Endpoints

### Phase 1 Preserved Endpoints
- `GET /health` — Backend, SQLite, Meko placeholder, and active `memory_provider` health
- `GET /api/v1/events`, `/signals`, `/investigations`, `/audits`, `/benchmarks`, `/memory`

### Phase 2 Intelligence & Memory Endpoints
| Method & Path | Purpose |
|---|---|
| `GET /api/v1/agents` | List all 4 agents (Login/Device operational, Transaction/Support Dev 2 placeholders) |
| `GET /api/v1/agents/login` | Login Agent status, rules, and latest execution |
| `GET /api/v1/agents/device` | Device Agent status, rules, and latest execution |
| `POST /api/v1/agents/login/analyze` | Analyze events with Login Agent and optionally persist signals/raw memory |
| `POST /api/v1/agents/device/analyze` | Analyze events with Device Agent and optionally persist signals/raw memory |
| `POST /api/v1/correlation/analyze` | Correlate signals across dimensions and time window |
| `POST /api/v1/verification/verify` | Verify correlated candidate and conditionally write to `SentinelX-Confirmed-Patterns` |
| `POST /api/v1/risk/score` | Compute deterministic `0-100` score, risk band, and reason codes |
| `GET /api/v1/memory/raw-signals` | Search `SentinelX-Raw-Signals` (`account_id`, `agent_id`, `severity`, `device_id`, `ip_address`, `q`) |
| `POST /api/v1/memory/raw-signals` | Write provisional raw signal record (`422` on sensitive keys) |
| `GET /api/v1/memory/confirmed-patterns` | Search `SentinelX-Confirmed-Patterns` (`account_id`, `device_id`, `ip_address`, `pattern_type`, `q`) |
| `POST /api/v1/memory/confirmed-patterns` | Write verified confirmed pattern (requires provenance and `source_signal_ids`) |
| `GET /api/v1/intelligence/summary` | Aggregate Command Centre snapshot |

---

## 6. Environment Variables & Mock Mode

See [`.env.example`](.env.example). By default:
- `MEMORY_PROVIDER=mock` and `MEMORY_FALLBACK_TO_MOCK=true` allow full local startup with **zero Meko credentials**.
- If `MEMORY_PROVIDER=meko` is set without credentials while `MEMORY_FALLBACK_TO_MOCK=true`, the backend automatically activates `MockMemoryAdapter` and reports `status: "fallback_mock"` in `/health`.
- If `MEMORY_FALLBACK_TO_MOCK=false` without Meko credentials, memory endpoints cleanly return HTTP `503`.

---

## 7. Local Setup, Running & Testing

### Backend (Port `8001`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

Backend lint & unit/integration tests:
```powershell
cd backend
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\pytest.exe
```

### Frontend (Port `3001`)
```powershell
cd frontend
npm install
npm run dev
```

Frontend verification:
```powershell
cd frontend
npm run typecheck
npm run lint
npm run build
```

---

## 8. Related Documentation
- [`docs/logics.md`](docs/logics.md) — Detailed rules, thresholds, formulas, and worked pipeline walkthrough
- [`docs/contracts.md`](docs/contracts.md) — Shared Phase 1 & Phase 2 data contracts and enums
- [`docs/developer2-integration.md`](docs/developer2-integration.md) — Developer 2 independent integration guide
- [`backend/fixtures/agent_scenarios.json`](backend/fixtures/agent_scenarios.json) — Normal and suspicious synthetic login/device test scenarios
