"""Deterministic Support Agent for TrailGuard Developer 2.

Evaluates `support_ticket`, `password_reset`, and `mfa_challenge` events
against configurable account-recovery, channel/context anomaly,
social-engineering indicator, MFA fatigue, and combination rules.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from app.agents.common import build_signal, dedupe_signals_for_event
from app.core.logging import get_logger
from app.schemas.contracts import (
    AgentId,
    EventContract,
    EventType,
    RecommendedAction,
    RelatedEntity,
    RelatedEntityType,
    SignalContract,
    SignalEvidence,
    SignalSeverity,
)

logger = get_logger("app.agents.support_agent")

SUPPORT_SIGNAL_TYPES: tuple[str, ...] = (
    "support_repeated_recovery_requests",
    "support_channel_change_anomaly",
    "support_social_engineering_indicators",
    "support_mfa_fatigue",
    "support_high_risk_combination",
)

_SUPPORTED_EVENT_TYPES = frozenset(
    {
        str(EventType.SUPPORT_TICKET),
        str(EventType.PASSWORD_RESET),
        str(EventType.MFA_CHALLENGE),
    }
)

_RECOVERY_REQUEST_TYPES = frozenset(
    {
        "account_recovery",
        "password_reset",
        "recovery",
        "phone_change",
        "email_change",
        "sim_swap_recovery",
    }
)

_SOCIAL_ENGINEERING_FLAGS: tuple[str, ...] = (
    "urgent_access_request",
    "bypass_mfa_requested",
    "identity_verification_failed",
    "agent_impersonation_reported",
    "recovery_code_requested",
)


@dataclass(frozen=True)
class SupportAgentConfig:
    """Configurable thresholds for the deterministic Support Agent."""

    recovery_window_minutes: int = 30
    recovery_count_threshold: int = 3
    mfa_fatigue_window_minutes: int = 10
    mfa_fatigue_count_threshold: int = 5
    combination_window_minutes: int = 60


@dataclass(frozen=True)
class SupportContext:
    """Optional injected support/recovery context kept separate from EventContract."""

    recent_support_events: Sequence[EventContract] = field(default_factory=tuple)
    recent_mfa_events: Sequence[EventContract] = field(default_factory=tuple)
    established_support_channels: Sequence[str] | None = None
    known_device_ids: Sequence[str] | None = None
    known_ip_addresses: Sequence[str] | None = None
    recent_mfa_count: int | None = None


def _extract_str(attributes: dict[str, Any], key: str) -> str | None:
    raw = attributes.get(key)
    if isinstance(raw, str):
        stripped = raw.strip()
        return stripped if stripped else None
    return None


def _within_lookback(prior_ts: Any, current_ts: Any, window_minutes: int) -> bool:
    delta = current_ts - prior_ts
    return timedelta(0) <= delta <= timedelta(minutes=window_minutes)


def _is_recovery_event(event: EventContract) -> bool:
    if str(event.event_type) == str(EventType.PASSWORD_RESET):
        return True
    req_type = _extract_str(event.attributes, "request_type")
    if req_type and req_type.lower() in _RECOVERY_REQUEST_TYPES:
        return True
    if _extract_str(event.attributes, "recovery_method") is not None:
        return True
    return False


def _ticket_entities(event: EventContract) -> list[RelatedEntity]:
    ticket_id = _extract_str(event.attributes, "support_ticket_id")
    if not ticket_id:
        return []
    return [
        RelatedEntity(
            entity_type=RelatedEntityType.TICKET,
            entity_id=ticket_id,
            relationship="support_ticket",
        )
    ]


def evaluate_repeated_recovery_requests(
    event: EventContract,
    config: SupportAgentConfig,
    context: SupportContext,
) -> SignalContract | None:
    """Rule A: Detect repeated password-reset or account-recovery requests."""
    if not _is_recovery_event(event):
        return None

    prior_recoveries = [
        prior
        for prior in context.recent_support_events
        if prior.event_id != event.event_id
        and prior.account_id == event.account_id
        and _is_recovery_event(prior)
        and _within_lookback(
            prior.event_timestamp,
            event.event_timestamp,
            config.recovery_window_minutes,
        )
    ]
    total_count = len(prior_recoveries) + 1
    if total_count < config.recovery_count_threshold:
        return None

    related_ids = sorted({prior.event_id for prior in prior_recoveries} | {event.event_id})
    severity = (
        SignalSeverity.HIGH
        if total_count >= config.recovery_count_threshold + 2
        else SignalSeverity.MEDIUM
    )
    confidence = min(0.95, 0.72 + 0.06 * (total_count - config.recovery_count_threshold))
    action = (
        RecommendedAction.TEMPORARY_LOCK
        if severity == SignalSeverity.HIGH
        else RecommendedAction.STEP_UP_MFA
    )

    evidence = [
        SignalEvidence(
            key="recovery_request_count",
            value=total_count,
            description=(
                f"{total_count} account-recovery or password-reset requests "
                f"within {config.recovery_window_minutes} minutes."
            ),
        ),
        SignalEvidence(
            key="recovery_window_minutes",
            value=config.recovery_window_minutes,
            description="Configured account-recovery lookback window in minutes.",
        ),
        SignalEvidence(
            key="related_event_ids",
            value=", ".join(related_ids),
            description="Event identifiers included in the recovery burst.",
        ),
    ]

    return build_signal(
        agent_id=AgentId.SUPPORT_AGENT,
        event=event,
        signal_type="support_repeated_recovery_requests",
        severity=severity,
        confidence=confidence,
        evidence=evidence,
        recommended_action=action,
        extra_entities=_ticket_entities(event),
    )


def evaluate_channel_change_anomaly(
    event: EventContract,
    context: SupportContext,
) -> SignalContract | None:
    """Rule B: Detect support-channel, device, or IP anomalies given historical context."""
    anomalies: list[str] = []
    evidence: list[SignalEvidence] = []

    current_channel = _extract_str(event.attributes, "support_channel") or str(event.channel)
    if context.established_support_channels:
        established = {ch.strip().lower() for ch in context.established_support_channels if ch}
        if established and current_channel.lower() not in established:
            anomalies.append("unusual_support_channel")
            evidence.append(
                SignalEvidence(
                    key="support_channel",
                    value=current_channel,
                    description=(
                        f"Support channel '{current_channel}' differs from established channels."
                    ),
                )
            )

    if context.known_device_ids and event.device_id:
        known_devices = {d.strip() for d in context.known_device_ids if d}
        if known_devices and event.device_id not in known_devices:
            anomalies.append("unusual_device_id")
            evidence.append(
                SignalEvidence(
                    key="unusual_device_id",
                    value=event.device_id,
                    description="Support interaction originated from an unfamiliar device_id.",
                )
            )

    if context.known_ip_addresses and event.ip_address:
        known_ips = {ip.strip() for ip in context.known_ip_addresses if ip}
        if known_ips and event.ip_address not in known_ips:
            anomalies.append("unusual_ip_address")
            evidence.append(
                SignalEvidence(
                    key="unusual_ip_address",
                    value=event.ip_address,
                    description="Support interaction originated from an unfamiliar IP address.",
                )
            )

    if not anomalies:
        return None

    is_recovery = _is_recovery_event(event)
    if is_recovery:
        evidence.append(
            SignalEvidence(
                key="paired_with_recovery",
                value=True,
                description="Channel/context anomaly occurred alongside account-recovery activity.",
            )
        )

    is_high = len(anomalies) >= 2 or (is_recovery and "unusual_support_channel" in anomalies)
    severity = SignalSeverity.HIGH if is_high else SignalSeverity.MEDIUM
    confidence = 0.84 if is_high else 0.70

    return build_signal(
        agent_id=AgentId.SUPPORT_AGENT,
        event=event,
        signal_type="support_channel_change_anomaly",
        severity=severity,
        confidence=confidence,
        evidence=evidence,
        recommended_action=RecommendedAction.STEP_UP_MFA,
        extra_entities=_ticket_entities(event),
    )


def evaluate_social_engineering_indicators(
    event: EventContract,
) -> SignalContract | None:
    """Rule C: Detect explicit structured social-engineering indicators."""
    triggered_flags = [
        flag for flag in _SOCIAL_ENGINEERING_FLAGS if event.attributes.get(flag) is True
    ]
    if not triggered_flags:
        return None

    high_risk_flags = {"agent_impersonation_reported", "bypass_mfa_requested"}
    is_high = len(triggered_flags) >= 2 or any(f in high_risk_flags for f in triggered_flags)
    severity = SignalSeverity.HIGH if is_high else SignalSeverity.MEDIUM
    confidence = min(0.95, 0.74 + 0.08 * (len(triggered_flags) - 1))
    action = (
        RecommendedAction.ESCALATE_REVIEW
        if severity == SignalSeverity.HIGH
        else RecommendedAction.STEP_UP_MFA
    )

    evidence: list[SignalEvidence] = [
        SignalEvidence(
            key="indicator_count",
            value=len(triggered_flags),
            description="Number of structured social-engineering indicators present.",
        ),
        SignalEvidence(
            key="indicators",
            value=", ".join(triggered_flags),
            description="Triggered structured social-engineering attributes.",
        ),
    ]

    return build_signal(
        agent_id=AgentId.SUPPORT_AGENT,
        event=event,
        signal_type="support_social_engineering_indicators",
        severity=severity,
        confidence=confidence,
        evidence=evidence,
        recommended_action=action,
        extra_entities=_ticket_entities(event),
    )


def evaluate_mfa_fatigue(
    event: EventContract,
    config: SupportAgentConfig,
    context: SupportContext,
) -> SignalContract | None:
    """Rule D: Detect repeated MFA challenges or explicit MFA fatigue reporting."""
    reported_fatigue = event.attributes.get("reported_mfa_fatigue") is True
    is_mfa_event = str(event.event_type) == str(EventType.MFA_CHALLENGE)

    if not is_mfa_event and not reported_fatigue:
        return None

    prior_mfa = [
        prior
        for prior in context.recent_mfa_events
        if prior.event_id != event.event_id
        and prior.account_id == event.account_id
        and str(prior.event_type) == str(EventType.MFA_CHALLENGE)
        and _within_lookback(
            prior.event_timestamp,
            event.event_timestamp,
            config.mfa_fatigue_window_minutes,
        )
    ]

    event_based_count = len(prior_mfa) + (1 if is_mfa_event else 0)
    explicit_count = (
        context.recent_mfa_count
        if context.recent_mfa_count is not None and context.recent_mfa_count >= 0
        else 0
    )
    total_count = max(event_based_count, explicit_count)

    if not reported_fatigue and total_count < config.mfa_fatigue_count_threshold:
        return None

    severity = SignalSeverity.HIGH
    is_severe_fatigue = (
        reported_fatigue or total_count >= config.mfa_fatigue_count_threshold + 2
    )
    confidence = 0.90 if is_severe_fatigue else 0.82
    action = (
        RecommendedAction.TEMPORARY_LOCK
        if is_severe_fatigue
        else RecommendedAction.STEP_UP_MFA
    )

    evidence = [
        SignalEvidence(
            key="mfa_challenge_count",
            value=total_count,
            description=(
                f"Observed {total_count} MFA challenges within "
                f"{config.mfa_fatigue_window_minutes} minutes."
            ),
        ),
        SignalEvidence(
            key="mfa_window_minutes",
            value=config.mfa_fatigue_window_minutes,
            description="Configured MFA fatigue lookback window in minutes.",
        ),
        SignalEvidence(
            key="reported_mfa_fatigue",
            value=reported_fatigue,
            description="Whether user or agent explicitly reported MFA fatigue.",
        ),
    ]

    return build_signal(
        agent_id=AgentId.SUPPORT_AGENT,
        event=event,
        signal_type="support_mfa_fatigue",
        severity=severity,
        confidence=confidence,
        evidence=evidence,
        recommended_action=action,
        extra_entities=_ticket_entities(event),
    )


def evaluate_support_high_risk_combination(
    event: EventContract,
    config: SupportAgentConfig,
    context: SupportContext,
    *,
    has_repeated_recovery: bool,
    has_channel_anomaly: bool,
) -> SignalContract | None:
    """Rule E: Detect high-risk combinations of support manipulation and recovery."""
    recent_window_events = [
        prior
        for prior in context.recent_support_events
        if prior.event_id != event.event_id
        and prior.account_id == event.account_id
        and _within_lookback(
            prior.event_timestamp,
            event.event_timestamp,
            config.combination_window_minutes,
        )
    ]
    all_window_events = [*recent_window_events, event]

    has_password_reset = any(
        str(e.event_type) == str(EventType.PASSWORD_RESET) for e in all_window_events
    )
    has_recovery = any(_is_recovery_event(e) for e in all_window_events)
    has_failed_verification = any(
        e.attributes.get("identity_verification_failed") is True for e in all_window_events
    )
    has_mfa_bypass = any(
        e.attributes.get("bypass_mfa_requested") is True for e in all_window_events
    )
    has_impersonation = any(
        e.attributes.get("agent_impersonation_reported") is True for e in all_window_events
    )

    triggered_combos: list[str] = []
    if has_failed_verification and has_password_reset:
        triggered_combos.append("failed_verification_plus_password_reset")
    if has_mfa_bypass and has_recovery:
        triggered_combos.append("mfa_bypass_plus_recovery_request")
    if has_impersonation and has_recovery:
        triggered_combos.append("agent_impersonation_plus_recovery_request")
    if has_repeated_recovery and has_channel_anomaly:
        triggered_combos.append("repeated_recovery_plus_channel_or_device_anomaly")

    if not triggered_combos:
        return None

    is_critical = (
        len(triggered_combos) >= 2
        or "mfa_bypass_plus_recovery_request" in triggered_combos
        or "agent_impersonation_plus_recovery_request" in triggered_combos
    )
    severity = SignalSeverity.CRITICAL if is_critical else SignalSeverity.HIGH
    confidence = 0.94 if is_critical else 0.86
    action = (
        RecommendedAction.TEMPORARY_LOCK
        if is_critical
        else RecommendedAction.ESCALATE_REVIEW
    )

    evidence = [
        SignalEvidence(
            key="combination_patterns",
            value=", ".join(triggered_combos),
            description="High-risk support and account-recovery combinations detected.",
        ),
        SignalEvidence(
            key="combination_count",
            value=len(triggered_combos),
            description="Number of distinct high-risk combinations triggered.",
        ),
    ]

    return build_signal(
        agent_id=AgentId.SUPPORT_AGENT,
        event=event,
        signal_type="support_high_risk_combination",
        severity=severity,
        confidence=confidence,
        evidence=evidence,
        recommended_action=action,
        extra_entities=_ticket_entities(event),
    )


class SupportAgent:
    """Deterministic domain agent evaluating support, recovery, and MFA telemetry."""

    def __init__(self, config: SupportAgentConfig | None = None) -> None:
        self.config = config or SupportAgentConfig()

    def analyze(
        self,
        event: EventContract,
        context: SupportContext | None = None,
    ) -> list[SignalContract]:
        """Evaluate one EventContract and return zero or more deterministic SignalContracts."""
        if str(event.event_type) not in _SUPPORTED_EVENT_TYPES:
            logger.debug(
                "Skipping non-support event",
                extra={"event_id": event.event_id, "event_type": str(event.event_type)},
            )
            return []

        ctx = context or SupportContext()
        candidates: list[SignalContract] = []

        recovery_sig = evaluate_repeated_recovery_requests(event, self.config, ctx)
        if recovery_sig is not None:
            candidates.append(recovery_sig)

        channel_sig = evaluate_channel_change_anomaly(event, ctx)
        if channel_sig is not None:
            candidates.append(channel_sig)

        social_eng_sig = evaluate_social_engineering_indicators(event)
        if social_eng_sig is not None:
            candidates.append(social_eng_sig)

        mfa_sig = evaluate_mfa_fatigue(event, self.config, ctx)
        if mfa_sig is not None:
            candidates.append(mfa_sig)

        combo_sig = evaluate_support_high_risk_combination(
            event,
            self.config,
            ctx,
            has_repeated_recovery=recovery_sig is not None,
            has_channel_anomaly=channel_sig is not None,
        )
        if combo_sig is not None:
            candidates.append(combo_sig)

        return dedupe_signals_for_event(candidates)
