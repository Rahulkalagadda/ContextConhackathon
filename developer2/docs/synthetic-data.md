# TrailGuard Developer 2 — Synthetic Dataset & Scenario Generator

## Overview
`app/generation/` deterministically generates chronological, contract-compliant account telemetry (`events.jsonl`) and evaluation-only labels (`ground_truth/ground_truth.json`) for benchmarking `no_memory` vs `shared_memory`.

## Scenario Catalogue
1. **`legitimate_baseline`** (`is_attack: false`): 6 benign patterns (normal login + transaction, spaced small payments, known-beneficiary bill payment, normal support inquiry, single approved MFA + login, self-service password reset + delayed normal transaction).
2. **`benign_cross_account_control`** (`is_attack: false`, `campaign_id: null`): Two distinct accounts sharing a harmless corporate NAT IP and ASN (`AS64496`) to test false cross-account correlation resistance.
3. **`credential_probing_ato`** (`is_attack: true`): Benign precursor login -> 3 failed logins -> new device change + login -> password reset -> MFA recovery bypass -> high-value transfer to new beneficiary.
4. **`support_social_engineering`** (`is_attack: true`): Benign precursor -> support ticket with `urgent_access_request` & `bypass_mfa_requested` -> `identity_verification_failed` & `recovery_code_requested` -> agent-assisted password reset -> high-value transfer.
5. **`mfa_fatigue_ato`** (`is_attack: true`): Benign precursor -> 5 rapid MFA push challenges with `reported_mfa_fatigue: true` -> suspicious login -> new-beneficiary transfer.
6. **`transaction_velocity_attack`** (`is_attack: true`): Benign precursor -> new device API login -> small test probing transactions -> velocity burst -> larger payout to new beneficiary.
7. **`distributed_campaign_ato`** (`is_attack: true`, shared `campaign_id`):
   - **Attack A (`attack_a_seed`)**: Establishes behavioral pattern (shared ASN, `device_fingerprint` family, `user_agent_family`, `recovery_script_signature`, `beneficiary_cluster`). Even-indexed variants stop before financial loss (`pre_loss_probe_detected`); odd-indexed variants include a moderate transaction.
   - **Attack B (`attack_b_target`)**: Occurs chronologically strictly after Attack A (`attack_b_start > attack_a_end`) on a distinct account with distinct `event_id`s, IP, and device, progressing to a fraudulent transfer.
8. **`benign_looking_multistage`** (`is_attack: true`): Low-severity IP shift -> delayed secondary device addition (+120m) -> delayed moderate transfer to new beneficiary (+240m).

## Ground-Truth Isolation Rules
- `events.jsonl` contains **only** frozen `EventContract` JSON objects (`event_id`, `account_id`, `event_type`, `event_timestamp`, `channel`, `device_id`, `ip_address`, `attributes`).
- `ground_truth/ground_truth.json` is stored separately and never imported by `app/agents/`.
- `dataset_manifest.json` stores configuration, aggregate counts, distributions, and SHA-256 checksums without event-level malicious labels.
- Re-running the CLI with the same `--seed` and parameters produces byte-for-byte identical artifacts and SHA-256 hashes.

## CLI Usage
Run from `developer2/backend/`:
```powershell
python -m app.generation.dataset_generator --seed 42 --accounts 20 --scenarios 30 --output ../../fixtures/generated
```
