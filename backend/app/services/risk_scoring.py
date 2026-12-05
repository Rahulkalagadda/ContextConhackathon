"""Pure, deterministic, versioned risk scoring engine for SentinelX."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.agents.common import deterministic_id
from app.schemas.contracts import RecommendedAction, RiskBand, SignalContract
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    CorrelationCandidate,
    RiskAssessment,
)

RISK_RULE_VERSION = "sentinelx-risk-v2.0"

_SEVERITY_FALLBACK_WEIGHTS: dict[str, float] = {
    "low": 8.0,
    "medium": 16.0,
    "high": 25.0,
    "critical": 34.0,
}

_SIGNAL_RULE_SPECS: dict[str, tuple[str, float]] = {
    "multiple_failed_login_attempts": ("MULTIPLE_FAILED_LOGINS", 22.0),
    "login_success_after_failures": ("SUCCESS_AFTER_FAILED_LOGINS", 28.0),
    "login_unfamiliar_ip": ("UNFAMILIAR_IP_LOGIN", 8.0),
    "login_unfamiliar_device": ("UNFAMILIAR_DEVICE", 10.0),
    "login_geo_inconsistency": ("IMPOSSIBLE_TRAVEL", 24.0),
    "login_unusual_hour": ("UNUSUAL_LOGIN_HOUR", 8.0),
    "device_first_seen": ("UNFAMILIAR_DEVICE", 10.0),
    "device_fingerprint_mismatch": ("DEVICE_FINGERPRINT_CHANGE", 26.0),
    "device_multi_account_reuse": ("DEVICE_REUSE_ACROSS_ACCOUNTS", 26.0),
    "device_suspicious_reuse": ("DEVICE_SUSPICIOUS_REUSE", 28.0),
    "rapid_device_switching": ("RAPID_DEVICE_CHANGES", 22.0),
    "device_confirmed_pattern_match": ("MATCHED_CONFIRMED_PATTERN", 30.0),
}


@dataclass(frozen=True)
class ScoringConfig:
    rule_version: str = RISK_RULE_VERSION
    signal_weights: dict[str, tuple[str, float]] = field(
        default_factory=lambda: dict(_SIGNAL_RULE_SPECS)
    )
    confirmed_pattern_bonus: float = 22.0
    shared_ip_bonus: float = 10.0
    multi_agent_bonus: float = 10.0


def _score_to_band_and_action(score: float) -> tuple[RiskBand, RecommendedAction]:
    if score < 25.0:
        return (
            RiskBand.LOW,
            RecommendedAction.ALLOW if score < 10.0 else RecommendedAction.MONITOR,
        )
    if score < 50.0:
        return (
            RiskBand.MEDIUM,
            RecommendedAction.MONITOR if score < 38.0 else RecommendedAction.STEP_UP_MFA,
        )
    if score < 75.0:
        return (RiskBand.HIGH, RecommendedAction.STEP_UP_MFA)
    return (
        RiskBand.CRITICAL,
        RecommendedAction.TEMPORARY_LOCK
        if score >= 85.0
        else RecommendedAction.ESCALATE_REVIEW,
    )


class RiskScoringEngine:
    """Deterministic risk calculator mapping signals + memory patterns to a 0-100 score."""

    def __init__(self, config: ScoringConfig | None = None) -> None:
        self.config = config or ScoringConfig()

    def score(
        self,
        signals: Sequence[SignalContract],
        confirmed_patterns: Sequence[ConfirmedPatternMemoryRecord] = (),
        correlation: CorrelationCandidate | None = None,
        assessed_at: datetime | None = None,
    ) -> RiskAssessment:
        """Compute deterministic score, band, reason codes, and recommendation."""
        now_utc = (assessed_at or datetime.now(UTC)).astimezone(UTC)

        # Deduplicate by signal_id AND by (signal_type, event_id) so duplicates never inflate.
        unique_by_id: dict[str, SignalContract] = {}
        for sig in signals:
            unique_by_id[sig.signal_id] = sig

        deduped_signals: list[SignalContract] = []
        seen_type_event: set[tuple[str, str]] = set()
        for sig in sorted(unique_by_id.values(), key=lambda s: (s.observed_at, s.signal_id)):
            key = (sig.signal_type, sig.event_id)
            if key not in seen_type_event:
                seen_type_event.add(key)
                deduped_signals.append(sig)

        # Aggregate max weighted contribution per reason code (prevents repeated rule spam).
        components: dict[str, float] = {}
        reason_codes: list[str] = []

        for sig in deduped_signals:
            if sig.signal_type in self.config.signal_weights:
                reason_code, base_weight = self.config.signal_weights[sig.signal_type]
            else:
                reason_code = f"SIGNAL_{sig.signal_type.upper()}"
                base_weight = _SEVERITY_FALLBACK_WEIGHTS.get(str(sig.severity), 12.0)

            contribution = round(base_weight * max(0.0, min(1.0, sig.confidence)), 2)
            # Keep max contribution per reason_code so repeating the same rule cannot inflate.
            prev = components.get(reason_code, 0.0)
            if contribution > prev:
                components[reason_code] = contribution
            if reason_code not in reason_codes:
                reason_codes.append(reason_code)

        # Shared suspicious IP bonus when correlation groups multiple signals via IP
        if (
            correlation is not None
            and "same_ip" in correlation.correlation_dimensions
            and len(deduped_signals) >= 2
        ):
            components["SHARED_SUSPICIOUS_IP"] = round(self.config.shared_ip_bonus, 2)
            if "SHARED_SUSPICIOUS_IP" not in reason_codes:
                reason_codes.append("SHARED_SUSPICIOUS_IP")

        # Multi-agent corroboration bonus when >=2 distinct agents contribute non-trivial signals
        distinct_agents = {str(sig.agent_id) for sig in deduped_signals}
        has_nontrivial = any(
            str(sig.severity) in {"medium", "high", "critical"} for sig in deduped_signals
        )
        if len(distinct_agents) >= 2 and has_nontrivial:
            components["MULTI_AGENT_CORROBORATION"] = round(
                self.config.multi_agent_bonus, 2
            )
            if "MULTI_AGENT_CORROBORATION" not in reason_codes:
                reason_codes.append("MULTI_AGENT_CORROBORATION")

        # Confirmed-pattern influence (matched explicitly or via correlation)
        accounts = {sig.account_id for sig in deduped_signals if sig.account_id}
        devices = {
            ent.entity_id
            for sig in deduped_signals
            for ent in sig.related_entities
            if str(ent.entity_type) == "device" and ent.entity_id
        }
        ips = {
            ent.entity_id
            for sig in deduped_signals
            for ent in sig.related_entities
            if str(ent.entity_type) == "ip_address" and ent.entity_id
        }

        matched_pattern_ids: set[str] = set(
            correlation.matched_pattern_ids if correlation is not None else []
        )
        for pat in confirmed_patterns:
            if (
                (accounts & set(pat.related_identifiers.account_ids))
                or (devices & set(pat.related_identifiers.device_ids))
                or (ips & set(pat.related_identifiers.ip_addresses))
            ):
                matched_pattern_ids.add(pat.pattern_id)

        if matched_pattern_ids:
            max_pat_conf = max(
                (
                    pat.confidence
                    for pat in confirmed_patterns
                    if pat.pattern_id in matched_pattern_ids
                ),
                default=0.85,
            )
            pat_score = round(self.config.confirmed_pattern_bonus * max_pat_conf, 2)
            existing_pat_score = components.get("MATCHED_CONFIRMED_PATTERN", 0.0)
            components["MATCHED_CONFIRMED_PATTERN"] = max(existing_pat_score, pat_score)
            if "MATCHED_CONFIRMED_PATTERN" not in reason_codes:
                reason_codes.append("MATCHED_CONFIRMED_PATTERN")

        if not reason_codes:
            reason_codes = ["NO_ACTIVE_SIGNALS"]

        raw_score = sum(components.values())
        final_score = round(min(100.0, max(0.0, raw_score)), 2)
        risk_band, recommendation = _score_to_band_and_action(final_score)

        eval_sig_ids = sorted(sig.signal_id for sig in deduped_signals)
        sorted_pat_ids = sorted(matched_pattern_ids)
        resolved_account = (
            correlation.account_id
            if correlation is not None and correlation.account_id
            else (sorted(accounts)[0] if len(accounts) == 1 else None)
        )

        return RiskAssessment(
            assessment_id=deterministic_id(
                "risk",
                self.config.rule_version,
                *eval_sig_ids,
                *sorted_pat_ids,
            ),
            account_id=resolved_account,
            correlation_id=correlation.correlation_id if correlation is not None else None,
            risk_score=final_score,
            risk_band=risk_band,
            reason_codes=sorted(reason_codes),
            score_components=components,
            recommendation=recommendation,
            rule_version=self.config.rule_version,
            evaluated_signal_ids=eval_sig_ids,
            matched_pattern_ids=sorted_pat_ids,
            assessed_at=now_utc,
        )
