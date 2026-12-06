# TrailGuard Developer 2 — Support Agent Specification

## Supported Event Types
- `support_ticket`
- `password_reset`
- `mfa_challenge`

All other `EventType` values are ignored cleanly (returning `[]`).

## Supported Event Attributes (`event.attributes`)
- `support_ticket_id` (`string`, optional): Emits a `ticket` `RelatedEntity` when present.
- `support_channel` (`string`, optional): Specific support sub-channel (defaults to `event.channel` when omitted).
- `request_type` (`string`, optional): E.g., `general_inquiry`, `account_recovery`, `password_reset`, `phone_change`, `email_change`, `sim_swap_recovery`.
- `recovery_method` (`string`, optional): E.g., `sms_otp`, `email_link`, `agent_assisted`.
- `urgent_access_request` (`bool`, optional)
- `bypass_mfa_requested` (`bool`, optional)
- `identity_verification_failed` (`bool`, optional)
- `agent_impersonation_reported` (`bool`, optional)
- `recovery_code_requested` (`bool`, optional)
- `mfa_challenge_result` (`string`, optional)
- `reported_mfa_fatigue` (`bool`, optional)

## Detection Rules & Defaults
1. `support_repeated_recovery_requests`: `>= 3` recovery/reset events within `30` minutes.
2. `support_channel_change_anomaly`: New `support_channel`, `device_id`, or `ip_address` relative to supplied historical context (`established_support_channels`, `known_device_ids`, `known_ip_addresses`). Never flags without historical context.
3. `support_social_engineering_indicators`: One or more explicit structured boolean indicators (`urgent_access_request`, `bypass_mfa_requested`, `identity_verification_failed`, `agent_impersonation_reported`, `recovery_code_requested`).
4. `support_mfa_fatigue`: `>= 5` `mfa_challenge` events within `10` minutes or `reported_mfa_fatigue: true`.
5. `support_high_risk_combination`: Multi-factor combinations within `60` minutes (failed verification + password reset, MFA bypass + recovery, impersonation + recovery, repeated recovery + channel/device anomaly).
