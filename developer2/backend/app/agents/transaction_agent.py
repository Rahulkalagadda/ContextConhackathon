"""Deterministic Transaction Agent for TrailGuard Developer 2.

Evaluates `transaction_initiated` events against configurable financial,
velocity, beneficiary, and prior-activity rules without randomness or
wall-clock dependencies.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal, InvalidOperation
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

logger = get_logger("app.agents.transaction_agent")

TRANSACTION_SIGNAL_TYPES: tuple[str, ...] = (
    "transaction_unusual_amount",
    "transaction_velocity_spike",
    "transaction_new_beneficiary",
    "transaction_after_suspicious_activity",
    "transaction_high_risk_combination",
)


@dataclass(frozen=True)
class TransactionAgentConfig:
    """Configurable thresholds for the deterministic Transaction Agent."""

    absolute_amount_threshold: Decimal = Decimal("2500.00")
    baseline_multiplier: Decimal = Decimal("3.0")
    min_baseline_amount: Decimal = Decimal("100.00")
    velocity_count_threshold: int = 3
    velocity_window_minutes: int = 15
    suspicious_activity_window_minutes: int = 60
    password_reset_window_minutes: int = 60
    balance_drain_ratio: Decimal = Decimal("0.85")


@dataclass(frozen=True)
class TransactionContext:
    """Optional injected historical/context data kept separate from EventContract."""

    baseline_avg_amount: Decimal | float | str | None = None
    known_beneficiaries: Sequence[str] | None = None
    recent_transactions: Sequence[EventContract] = field(default_factory=tuple)
    recent_events: Sequence[EventContract] = field(default_factory=tuple)
    prior_suspicious_signals: Sequence[SignalContract] = field(default_factory=tuple)


def parse_decimal(value: Any) -> Decimal | None:
    """Safely parse numeric/string values into finite Decimal; return None if invalid."""
    if value is None or isinstance(value, bool):
        return None
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    if not dec.is_finite():
        return None
    return dec


def _extract_str(attributes: dict[str, Any], key: str) -> str | None:
    raw = attributes.get(key)
    if isinstance(raw, str):
        stripped = raw.strip()
        return stripped if stripped else None
    return None


def _within_lookback(
    prior_ts: Any,
    current_ts: Any,
    window_minutes: int,
) -> bool:
    delta = current_ts - prior_ts
    return timedelta(0) <= delta <= timedelta(minutes=window_minutes)


def evaluate_unusual_amount(
    event: EventContract,
    config: TransactionAgentConfig,
    context: TransactionContext,
) -> SignalContract | None:
    """Rule 1: Detect transactions exceeding absolute or account-baseline thresholds."""
    amount = parse_decimal(event.attributes.get("amount"))
    if amount is None or amount <= Decimal("0"):
        return None

    currency = _extract_str(event.attributes, "currency") or "UNKNOWN"
    baseline = parse_decimal(context.baseline_avg_amount)
    balance = parse_decimal(event.attributes.get("account_balance"))

    exceeds_absolute = amount >= config.absolute_amount_threshold
    exceeds_baseline = (
        baseline is not None
        and baseline > Decimal("0")
        and amount >= config.min_baseline_amount
        and amount >= (baseline * config.baseline_multiplier)
    )

    if not exceeds_absolute and not exceeds_baseline:
        return None

    evidence: list[SignalEvidence] = [
        SignalEvidence(
            key="amount",
            value=float(amount),
            description=f"Transaction amount ({amount} {currency}) evaluated.",
        ),
        SignalEvidence(
            key="currency",
            value=currency,
            description="Reported transaction currency.",
        ),
    ]
    if exceeds_absolute:
        evidence.append(
            SignalEvidence(
                key="absolute_threshold",
                value=float(config.absolute_amount_threshold),
                description="Transaction meets or exceeds absolute high-value threshold.",
            )
        )
    if exceeds_baseline and baseline is not None:
        ratio = (amount / baseline).quantize(Decimal("0.01"))
        evidence.append(
            SignalEvidence(
                key="baseline_avg_amount",
                value=float(baseline),
                description=f"Amount is {ratio}x the account historical average.",
            )
        )
    if balance is not None and balance > Decimal("0"):
        drain_ratio = (amount / balance).quantize(Decimal("0.01"))
        if drain_ratio >= config.balance_drain_ratio:
            evidence.append(
                SignalEvidence(
                    key="balance_drain_ratio",
                    value=float(drain_ratio),
                    description="Transaction consumes a high proportion of available balance.",
                )
            )

    if exceeds_absolute and exceeds_baseline:
        severity = SignalSeverity.HIGH
        confidence = 0.88
        action = RecommendedAction.STEP_UP_MFA
    elif amount >= (config.absolute_amount_threshold * Decimal("2")):
        severity = SignalSeverity.HIGH
        confidence = 0.85
        action = RecommendedAction.STEP_UP_MFA
    else:
        severity = SignalSeverity.MEDIUM
        confidence = 0.72
        action = RecommendedAction.STEP_UP_MFA

    return build_signal(
        agent_id=AgentId.TRANSACTION_AGENT,
        event=event,
        signal_type="transaction_unusual_amount",
        severity=severity,
        confidence=confidence,
        evidence=evidence,
        recommended_action=action,
    )


def evaluate_velocity_spike(
    event: EventContract,
    config: TransactionAgentConfig,
    context: TransactionContext,
) -> SignalContract | None:
    """Rule 2: Detect rapid repeated transactions within a configurable time window."""
    recent_in_window = [
        prior
        for prior in context.recent_transactions
        if prior.event_id != event.event_id
        and prior.account_id == event.account_id
        and str(prior.event_type) == str(EventType.TRANSACTION_INITIATED)
        and _within_lookback(
            prior.event_timestamp,
            event.event_timestamp,
            config.velocity_window_minutes,
        )
    ]

    total_count = len(recent_in_window) + 1
    if total_count < config.velocity_count_threshold:
        return None

    severity = (
        SignalSeverity.HIGH
        if total_count >= config.velocity_count_threshold + 2
        else SignalSeverity.MEDIUM
    )
    confidence = min(0.95, 0.68 + 0.06 * (total_count - config.velocity_count_threshold))
    action = (
        RecommendedAction.TEMPORARY_LOCK
        if severity == SignalSeverity.HIGH
        else RecommendedAction.STEP_UP_MFA
    )

    evidence = [
        SignalEvidence(
            key="transaction_count_in_window",
            value=total_count,
            description=(
                f"{total_count} transactions observed within "
                f"{config.velocity_window_minutes} minutes."
            ),
        ),
        SignalEvidence(
            key="velocity_window_minutes",
            value=config.velocity_window_minutes,
            description="Configured transaction velocity lookback window.",
        ),
    ]

    return build_signal(
        agent_id=AgentId.TRANSACTION_AGENT,
        event=event,
        signal_type="transaction_velocity_spike",
        severity=severity,
        confidence=confidence,
        evidence=evidence,
        recommended_action=action,
    )


def evaluate_new_beneficiary(
    event: EventContract,
    context: TransactionContext,
) -> SignalContract | None:
    """Rule 3: Detect a beneficiary absent from supplied known-beneficiary history."""
    beneficiary_id = _extract_str(event.attributes, "beneficiary_id")
    if not beneficiary_id:
        return None

    explicit_new_flag = event.attributes.get("is_new_beneficiary") is True
    history_supplied = context.known_beneficiaries is not None
    absent_from_history = history_supplied and beneficiary_id not in set(
        context.known_beneficiaries or ()
    )

    if not explicit_new_flag and not absent_from_history:
        return None

    evidence = [
        SignalEvidence(
            key="beneficiary_id",
            value=beneficiary_id,
            description="Beneficiary identifier is not in the account's known beneficiaries.",
        ),
        SignalEvidence(
            key="known_beneficiary_count",
            value=len(context.known_beneficiaries) if context.known_beneficiaries else 0,
            description="Count of known beneficiaries in supplied account history.",
        ),
    ]

    return build_signal(
        agent_id=AgentId.TRANSACTION_AGENT,
        event=event,
        signal_type="transaction_new_beneficiary",
        severity=SignalSeverity.LOW,
        confidence=0.62,
        evidence=evidence,
        recommended_action=RecommendedAction.MONITOR,
    )


def evaluate_after_suspicious_activity(
    event: EventContract,
    config: TransactionAgentConfig,
    context: TransactionContext,
) -> SignalContract | None:
    """Rule 4: Detect transactions shortly after prior medium/high/critical signals."""
    suspicious_severities = {
        str(SignalSeverity.MEDIUM),
        str(SignalSeverity.HIGH),
        str(SignalSeverity.CRITICAL),
    }
    matching_signals = [
        sig
        for sig in context.prior_suspicious_signals
        if sig.account_id == event.account_id
        and str(sig.severity) in suspicious_severities
        and _within_lookback(
            sig.observed_at,
            event.event_timestamp,
            config.suspicious_activity_window_minutes,
        )
    ]

    if not matching_signals:
        return None

    has_critical = any(str(s.severity) == str(SignalSeverity.CRITICAL) for s in matching_signals)
    severity = SignalSeverity.CRITICAL if has_critical else SignalSeverity.HIGH
    confidence = 0.90 if has_critical else 0.80
    action = (
        RecommendedAction.ESCALATE_REVIEW
        if has_critical
        else RecommendedAction.STEP_UP_MFA
    )

    prior_types = sorted({sig.signal_type for sig in matching_signals})
    evidence = [
        SignalEvidence(
            key="prior_suspicious_signal_count",
            value=len(matching_signals),
            description=(
                f"Transaction occurred within {config.suspicious_activity_window_minutes} "
                "minutes of prior suspicious account signals."
            ),
        ),
        SignalEvidence(
            key="prior_signal_types",
            value=", ".join(prior_types),
            description="Distinct prior suspicious signal types linked to this account.",
        ),
    ]

    extra_entities: list[RelatedEntity] = []
    for sig in matching_signals:
        for ent in sig.related_entities:
            if str(ent.entity_type) in {
                str(RelatedEntityType.DEVICE),
                str(RelatedEntityType.IP_ADDRESS),
                str(RelatedEntityType.TICKET),
                str(RelatedEntityType.SESSION),
            }:
                extra_entities.append(ent)

    return build_signal(
        agent_id=AgentId.TRANSACTION_AGENT,
        event=event,
        signal_type="transaction_after_suspicious_activity",
        severity=severity,
        confidence=confidence,
        evidence=evidence,
        recommended_action=action,
        extra_entities=extra_entities,
    )


def evaluate_high_risk_combination(
    event: EventContract,
    config: TransactionAgentConfig,
    context: TransactionContext,
    *,
    has_unusual_amount: bool,
    has_velocity_spike: bool,
    has_new_beneficiary: bool,
) -> SignalContract | None:
    """Rule 5: Detect high-risk combinations such as post-reset or new-beneficiary bursts."""
    recent_resets = [
        prior
        for prior in context.recent_events
        if prior.event_id != event.event_id
        and prior.account_id == event.account_id
        and str(prior.event_type) == str(EventType.PASSWORD_RESET)
        and _within_lookback(
            prior.event_timestamp,
            event.event_timestamp,
            config.password_reset_window_minutes,
        )
    ]
    after_password_reset = len(recent_resets) > 0

    triggered_combos: list[str] = []
    if has_new_beneficiary and has_unusual_amount:
        triggered_combos.append("new_beneficiary_plus_unusual_amount")
    if has_velocity_spike and has_new_beneficiary:
        triggered_combos.append("velocity_spike_plus_new_beneficiary")
    if after_password_reset:
        triggered_combos.append("transaction_after_password_reset")

    if not triggered_combos:
        return None

    is_critical = len(triggered_combos) >= 2 or (
        after_password_reset and (has_new_beneficiary or has_unusual_amount)
    )
    severity = SignalSeverity.CRITICAL if is_critical else SignalSeverity.HIGH
    confidence = 0.94 if is_critical else 0.84
    action = (
        RecommendedAction.TEMPORARY_LOCK
        if is_critical
        else RecommendedAction.ESCALATE_REVIEW
    )

    evidence: list[SignalEvidence] = [
        SignalEvidence(
            key="combination_patterns",
            value=", ".join(triggered_combos),
            description="High-risk multi-factor transaction combinations detected.",
        ),
        SignalEvidence(
            key="combination_count",
            value=len(triggered_combos),
            description="Number of distinct high-risk combinations triggered.",
        ),
    ]
    beneficiary_id = _extract_str(event.attributes, "beneficiary_id")
    if beneficiary_id:
        evidence.append(
            SignalEvidence(
                key="beneficiary_id",
                value=beneficiary_id,
                description="Target beneficiary involved in the high-risk combination.",
            )
        )
    if after_password_reset:
        evidence.append(
            SignalEvidence(
                key="recent_password_reset_event_id",
                value=recent_resets[-1].event_id,
                description=(
                    f"Password reset occurred within {config.password_reset_window_minutes} "
                    "minutes prior to transaction."
                ),
            )
        )

    return build_signal(
        agent_id=AgentId.TRANSACTION_AGENT,
        event=event,
        signal_type="transaction_high_risk_combination",
        severity=severity,
        confidence=confidence,
        evidence=evidence,
        recommended_action=action,
    )


class TransactionAgent:
    """Deterministic domain agent evaluating `transaction_initiated` telemetry."""

    def __init__(self, config: TransactionAgentConfig | None = None) -> None:
        self.config = config or TransactionAgentConfig()

    def analyze(
        self,
        event: EventContract,
        context: TransactionContext | None = None,
    ) -> list[SignalContract]:
        """Evaluate one EventContract and return zero or more deterministic SignalContracts."""
        if str(event.event_type) != str(EventType.TRANSACTION_INITIATED):
            logger.debug(
                "Skipping non-transaction event",
                extra={"event_id": event.event_id, "event_type": str(event.event_type)},
            )
            return []

        ctx = context or TransactionContext()
        candidates: list[SignalContract] = []

        unusual_amount_sig = evaluate_unusual_amount(event, self.config, ctx)
        if unusual_amount_sig is not None:
            candidates.append(unusual_amount_sig)

        velocity_sig = evaluate_velocity_spike(event, self.config, ctx)
        if velocity_sig is not None:
            candidates.append(velocity_sig)

        new_beneficiary_sig = evaluate_new_beneficiary(event, ctx)
        if new_beneficiary_sig is not None:
            candidates.append(new_beneficiary_sig)

        after_suspicious_sig = evaluate_after_suspicious_activity(event, self.config, ctx)
        if after_suspicious_sig is not None:
            candidates.append(after_suspicious_sig)

        combo_sig = evaluate_high_risk_combination(
            event,
            self.config,
            ctx,
            has_unusual_amount=unusual_amount_sig is not None,
            has_velocity_spike=velocity_sig is not None,
            has_new_beneficiary=new_beneficiary_sig is not None,
        )
        if combo_sig is not None:
            candidates.append(combo_sig)

        return dedupe_signals_for_event(candidates)
