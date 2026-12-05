"""Deterministic verification service creating verified SentinelX-Confirmed-Patterns."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from app.agents.common import deterministic_id
from app.memory.adapter import MemoryAdapter
from app.schemas.contracts import SignalContract
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    ConfirmedPatternQuery,
    CorrelationCandidate,
    PatternProvenance,
    RawSignalMemoryRecord,
    RelatedPatternIdentifiers,
    VerificationDecisionResult,
    VerificationOutcome,
    VerificationProvenance,
)

VERIFICATION_RULE_VERSION = "sentinelx-verify-v2.0"

_HIGH_RISK_SIGNAL_TYPES = frozenset(
    {
        "login_success_after_failures",
        "login_geo_inconsistency",
        "device_fingerprint_mismatch",
        "device_multi_account_reuse",
        "device_suspicious_reuse",
        "device_confirmed_pattern_match",
        "rapid_device_switching",
    }
)


def _derive_pattern_type(
    signals: Sequence[SignalContract],
    matched_pattern_ids: Sequence[str],
) -> str:
    agents = {str(sig.agent_id) for sig in signals}
    if matched_pattern_ids:
        return "confirmed_pattern_recurrence"
    if "login_agent" in agents and "device_agent" in agents:
        return "multi_agent_login_device_ato"
    sig_types = sorted({sig.signal_type for sig in signals})
    return f"verified_{sig_types[0]}"


def _collect_identifiers(
    candidate: CorrelationCandidate,
    signals: Sequence[SignalContract],
) -> RelatedPatternIdentifiers:
    accounts = {sig.account_id for sig in signals if sig.account_id}
    if candidate.account_id:
        accounts.add(candidate.account_id)
    devices = set(candidate.device_ids)
    ips = set(candidate.ip_addresses)
    for sig in signals:
        for ent in sig.related_entities:
            if str(ent.entity_type) == "device" and ent.entity_id.strip():
                devices.add(ent.entity_id.strip())
            elif str(ent.entity_type) == "ip_address" and ent.entity_id.strip():
                ips.add(ent.entity_id.strip())
            elif str(ent.entity_type) == "account" and ent.entity_id.strip():
                accounts.add(ent.entity_id.strip())
    return RelatedPatternIdentifiers(
        account_ids=sorted(accounts),
        device_ids=sorted(devices),
        ip_addresses=sorted(ips),
    )


class VerificationService:
    """Evaluates correlated candidates using deterministic rules."""

    def verify(
        self,
        candidate: CorrelationCandidate,
        signals: Sequence[SignalContract],
        historical_evidence: Sequence[RawSignalMemoryRecord] = (),
        existing_patterns: Sequence[ConfirmedPatternMemoryRecord] = (),
        memory_adapter: MemoryAdapter | None = None,
        evaluated_at: datetime | None = None,
    ) -> VerificationDecisionResult:
        """Deterministically decide verified/provisional/rejected/insufficient_evidence."""
        now_utc = (evaluated_at or datetime.now(UTC)).astimezone(UTC)
        sig_by_id = {sig.signal_id: sig for sig in signals}
        candidate_signals = [
            sig_by_id[sid] for sid in candidate.source_signal_ids if sid in sig_by_id
        ]

        source_signal_ids = sorted(
            sig.signal_id for sig in candidate_signals
        ) or list(candidate.source_signal_ids)
        source_event_ids = list(
            dict.fromkeys(
                [sig.event_id for sig in candidate_signals] or candidate.source_event_ids
            )
        )

        def _decision(
            outcome: VerificationOutcome,
            reason_codes: list[str],
            explanation: str,
            method: str,
            confirmed_pattern: ConfirmedPatternMemoryRecord | None = None,
            created_new: bool = False,
        ) -> VerificationDecisionResult:
            return VerificationDecisionResult(
                decision_id=deterministic_id(
                    "dec", candidate.correlation_id, outcome, *reason_codes
                ),
                correlation_id=candidate.correlation_id,
                outcome=outcome,
                reason_codes=reason_codes,
                explanation=explanation,
                provenance=VerificationProvenance(
                    source_signal_ids=source_signal_ids,
                    source_event_ids=source_event_ids,
                    matched_pattern_ids=list(candidate.matched_pattern_ids),
                    verification_method=method,
                    rule_version=VERIFICATION_RULE_VERSION,
                    evaluated_at=now_utc,
                ),
                confirmed_pattern=confirmed_pattern,
                created_new_pattern=created_new,
            )

        if not candidate_signals:
            return _decision(
                outcome="insufficient_evidence",
                reason_codes=["NO_SOURCE_SIGNALS"],
                explanation="Candidate references no resolvable source signals.",
                method="deterministic_evidence_check",
            )

        all_patterns = list(existing_patterns)
        if memory_adapter is not None:
            persisted = memory_adapter.search_confirmed_patterns(ConfirmedPatternQuery(limit=500))
            known_ids = {p.pattern_id for p in all_patterns}
            for pat in persisted:
                if pat.pattern_id not in known_ids:
                    all_patterns.append(pat)

        sig_key = tuple(sorted(source_signal_ids))
        for existing in all_patterns:
            if tuple(sorted(existing.source_signal_ids)) == sig_key:
                return _decision(
                    outcome="verified",
                    reason_codes=existing.provenance.reason_codes or ["MULTI_AGENT_CORROBORATED"],
                    explanation=(
                        f"Verified candidate matched existing confirmed pattern "
                        f"'{existing.pattern_id}'; preserved without duplication."
                    ),
                    method=existing.verification_method,
                    confirmed_pattern=existing,
                    created_new=False,
                )

        matched_pattern_ids = set(candidate.matched_pattern_ids)
        for pat in all_patterns:
            if tuple(sorted(pat.source_signal_ids)) == sig_key:
                continue
            if (
                candidate.account_id and candidate.account_id in pat.related_identifiers.account_ids
            ) or (set(candidate.device_ids) & set(pat.related_identifiers.device_ids)) or (
                set(candidate.ip_addresses) & set(pat.related_identifiers.ip_addresses)
            ):
                matched_pattern_ids.add(pat.pattern_id)

        severities = {str(sig.severity) for sig in candidate_signals}
        distinct_agents = {str(sig.agent_id) for sig in candidate_signals}
        distinct_types = {sig.signal_type for sig in candidate_signals}
        max_conf = max(sig.confidence for sig in candidate_signals)
        mean_conf = sum(sig.confidence for sig in candidate_signals) / len(candidate_signals)

        # Rule R1: Reject purely low-severity benign novelty without any corroborating risk
        if (
            severities == {"low"}
            and max_conf < 0.50
            and not matched_pattern_ids
            and not (distinct_types & _HIGH_RISK_SIGNAL_TYPES)
        ):
            return _decision(
                outcome="rejected",
                reason_codes=["BENIGN_NOVELTY_ONLY"],
                explanation=(
                    "Signals reflect low-confidence novelty observations only (e.g. new IP or "
                    "new device without failed bursts, reuse, or pattern matches); rejected from "
                    "confirmed-pattern promotion."
                ),
                method="deterministic_benign_filter",
            )

        reason_codes: list[str] = []
        method = "deterministic_multi_factor_verification"

        has_high_or_crit = bool(severities & {"high", "critical"})
        has_med_or_above = bool(severities & {"medium", "high", "critical"})

        # Rule V1: Multi-agent corroboration
        if len(distinct_agents) >= 2 and has_high_or_crit and mean_conf >= 0.70:
            reason_codes.append("MULTI_AGENT_CORROBORATED")
            method = "deterministic_multi_agent_corroboration"

        # Rule V2: Existing confirmed pattern + active anomaly
        if matched_pattern_ids and has_med_or_above and max_conf >= 0.65:
            reason_codes.append("CONFIRMED_PATTERN_CORROBORATED")
            method = "deterministic_pattern_corroboration"

        # Rule V3: Critical multi-signal attack chain (including historical raw memory backing)
        has_high_risk_type = bool(distinct_types & _HIGH_RISK_SIGNAL_TYPES)
        corroborating_history = [
            raw
            for raw in historical_evidence
            if raw.signal_id not in set(source_signal_ids)
            and (
                (candidate.account_id and raw.account_id == candidate.account_id)
                or any(
                    str(ent.entity_type) == "device" and ent.entity_id in set(candidate.device_ids)
                    for ent in raw.related_entities
                )
            )
            and str(raw.severity) in {"medium", "high", "critical"}
        ]
        if (
            has_high_or_crit
            and has_high_risk_type
            and (len(distinct_types) >= 2 or len(corroborating_history) >= 1)
            and mean_conf >= 0.72
        ):
            reason_codes.append("CRITICAL_ATTACK_CHAIN")
            if corroborating_history:
                reason_codes.append("HISTORICAL_RAW_MEMORY_BACKED")

        if not reason_codes:
            if len(candidate_signals) < 2 and not corroborating_history:
                return _decision(
                    outcome="insufficient_evidence",
                    reason_codes=["SINGLE_SOURCE_UNCORROBORATED"],
                    explanation=(
                        "Insufficient corroborating evidence: single signal without supporting "
                        "cross-agent signals or historical memory evidence."
                    ),
                    method="deterministic_corroboration_check",
                )
            return _decision(
                outcome="provisional",
                reason_codes=["CORROBORATION_BELOW_VERIFICATION_THRESHOLD"],
                explanation=(
                    "Correlated group remains provisional because multi-agent high-confidence "
                    "verification criteria were not met."
                ),
                method="deterministic_corroboration_check",
            )

        # Verified outcome -> create or reuse ConfirmedPatternMemoryRecord (idempotent)
        pattern_type = _derive_pattern_type(candidate_signals, sorted(matched_pattern_ids))
        pattern_id = deterministic_id("pat", pattern_type, *source_signal_ids)
        sig_key = tuple(sorted(source_signal_ids))

        for existing in all_patterns:
            if existing.pattern_id == pattern_id or (
                existing.pattern_type == pattern_type
                and tuple(sorted(existing.source_signal_ids)) == sig_key
            ):
                return _decision(
                    outcome="verified",
                    reason_codes=reason_codes,
                    explanation=(
                        f"Verified candidate matched existing confirmed pattern "
                        f"'{existing.pattern_id}'; preserved without duplication."
                    ),
                    method=method,
                    confirmed_pattern=existing,
                    created_new=False,
                )

        identifiers = _collect_identifiers(candidate, candidate_signals)
        evidence_summary = [
            f"[{sig.signal_id}] {sig.agent_id}:{sig.signal_type} "
            f"({sig.severity}, conf={sig.confidence:.2f})"
            for sig in candidate_signals
        ]
        new_pattern = ConfirmedPatternMemoryRecord(
            pattern_id=pattern_id,
            pattern_type=pattern_type,
            description=(
                f"Verified {pattern_type.replace('_', ' ')} across "
                f"{len(source_signal_ids)} correlated signals "
                f"({', '.join(sorted(distinct_agents))})."
            ),
            related_identifiers=identifiers,
            source_signal_ids=source_signal_ids,
            source_event_ids=source_event_ids,
            verification_method=method,
            provenance=PatternProvenance(
                correlation_id=candidate.correlation_id,
                verified_by="sentinelx_verification_service",
                rule_version=VERIFICATION_RULE_VERSION,
                reason_codes=reason_codes,
                evidence_summary=evidence_summary,
                verified_at=now_utc,
            ),
            confidence=round(min(0.99, max(mean_conf, candidate.correlation_confidence)), 4),
            created_at=now_utc,
        )

        if memory_adapter is not None:
            new_pattern = memory_adapter.write_confirmed_pattern(new_pattern)

        return _decision(
            outcome="verified",
            reason_codes=reason_codes,
            explanation=(
                f"Verified candidate promoted to new confirmed pattern '{new_pattern.pattern_id}' "
                f"with preserved provenance ({len(source_signal_ids)} signals)."
            ),
            method=method,
            confirmed_pattern=new_pattern,
            created_new=True,
        )
