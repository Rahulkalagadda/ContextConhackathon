"""Unit tests for deterministic RiskScoringEngine across bands, boundaries, and dedup."""

from __future__ import annotations

from app.schemas.contracts import RelatedEntity, SignalContract, SignalEvidence
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    CorrelationCandidate,
    PatternProvenance,
    RelatedPatternIdentifiers,
)
from app.services.risk_scoring import RISK_RULE_VERSION, RiskScoringEngine


def _sig(
    signal_id: str,
    agent_id: str = "login_agent",
    signal_type: str = "login_unfamiliar_ip",
    severity: str = "low",
    confidence: float = 0.5,
    account_id: str = "acct_r1",
    event_id: str | None = None,
    device_id: str | None = "dev_r1",
    ip_address: str | None = "198.51.100.10",
) -> SignalContract:
    entities = [RelatedEntity(entity_type="account", entity_id=account_id, relationship="target")]
    if device_id:
        entities.append(
            RelatedEntity(entity_type="device", entity_id=device_id, relationship="dev")
        )
    if ip_address:
        entities.append(
            RelatedEntity(entity_type="ip_address", entity_id=ip_address, relationship="ip")
        )
    return SignalContract(
        signal_id=signal_id,
        agent_id=agent_id,
        account_id=account_id,
        event_id=event_id or f"evt_{signal_id}",
        signal_type=signal_type,
        severity=severity,
        confidence=confidence,
        observed_at="2026-12-05T10:00:00Z",
        evidence=[SignalEvidence(key="k", value=1, description="evidence")],
        related_entities=entities,
        recommended_action="monitor",
    )


def test_risk_scoring_determinism_and_duplicate_non_inflation() -> None:
    engine = RiskScoringEngine()
    s1 = _sig("s1", "login_agent", "multiple_failed_login_attempts", "high", 0.85)
    s2 = _sig("s2", "device_agent", "device_multi_account_reuse", "high", 0.80)

    first = engine.score([s1, s2])
    second = engine.score([s2, s1, s1, s2])  # reversed and duplicated by signal_id

    assert first.risk_score == second.risk_score
    assert first.risk_band == second.risk_band
    assert first.reason_codes == second.reason_codes
    assert first.rule_version == RISK_RULE_VERSION

    # Distinct signal_ids for the exact same rule/event also must not double-count.
    s1_clone = _sig(
        "s1_clone",
        "login_agent",
        "multiple_failed_login_attempts",
        "high",
        0.85,
        event_id=s1.event_id,
    )
    third = engine.score([s1, s1_clone, s2])
    assert third.risk_score == first.risk_score


def test_risk_scoring_all_bands_and_new_device_safety() -> None:
    engine = RiskScoringEngine()

    # Empty / missing signals -> 0.0 Low
    empty = engine.score([])
    assert empty.risk_score == 0.0
    assert empty.risk_band == "low"
    assert empty.recommendation == "allow"
    assert empty.reason_codes == ["NO_ACTIVE_SIGNALS"]

    # Single new device NEVER receives high or maximum risk.
    new_dev = _sig("s_newdev", "device_agent", "device_first_seen", "low", 0.5)
    low_res = engine.score([new_dev])
    assert low_res.risk_score == 5.0
    assert low_res.risk_band == "low"
    assert "UNFAMILIAR_DEVICE" in low_res.reason_codes

    # Moderate band (25 - 49.99): success after failures at 0.9 conf -> 28 * 0.9 = 25.2
    med_sig = _sig("s_med", "login_agent", "login_success_after_failures", "high", 0.9)
    med_res = engine.score([med_sig])
    assert 25.0 <= med_res.risk_score < 50.0
    assert med_res.risk_band == "medium"

    # High band (50 - 74.99): failed burst (19.8) + success (25.2) + new device (8.0) = 53.0.
    high_res = engine.score(
        [
            _sig("s_f", "login_agent", "multiple_failed_login_attempts", "high", 0.9),
            med_sig,
            _sig("s_d", "login_agent", "login_unfamiliar_device", "low", 0.8),
        ]
    )
    assert 50.0 <= high_res.risk_score < 75.0
    assert high_res.risk_band == "high"
    assert high_res.recommendation == "step_up_mfa"

    # Critical band (75 - 100): multi-agent + confirmed pattern + shared IP correlation
    s_login = _sig("s_c1", "login_agent", "login_success_after_failures", "high", 0.95)
    s_dev = _sig("s_c2", "device_agent", "device_multi_account_reuse", "critical", 0.95)
    pat = ConfirmedPatternMemoryRecord(
        pattern_id="pat_crit_1",
        pattern_type="multi_agent_login_device_ato",
        description="Verified ATO pattern",
        related_identifiers=RelatedPatternIdentifiers(device_ids=["dev_r1"]),
        source_signal_ids=["sig_prev"],
        source_event_ids=["evt_prev"],
        verification_method="deterministic_multi_agent_corroboration",
        provenance=PatternProvenance(
            verified_by="sentinelx_verification_service",
            rule_version="sentinelx-verify-v2.0",
            reason_codes=["MULTI_AGENT_CORROBORATED"],
            verified_at="2026-12-05T09:00:00Z",
        ),
        confidence=0.95,
        created_at="2026-12-05T09:00:00Z",
    )
    corr = CorrelationCandidate(
        correlation_id="corr_c1",
        account_id="acct_r1",
        device_ids=["dev_r1"],
        ip_addresses=["198.51.100.10"],
        source_signal_ids=["s_c1", "s_c2"],
        source_event_ids=["evt_s_c1", "evt_s_c2"],
        agent_ids=["device_agent", "login_agent"],
        correlation_dimensions=["same_account", "same_ip", "confirmed_pattern_match"],
        correlation_reasons=["Shared account and IP"],
        matched_pattern_ids=["pat_crit_1"],
        correlation_confidence=0.9,
        window_minutes=60,
        window_start="2026-12-05T10:00:00Z",
        window_end="2026-12-05T10:00:00Z",
    )
    crit_res = engine.score([s_login, s_dev], confirmed_patterns=[pat], correlation=corr)
    assert 75.0 <= crit_res.risk_score <= 100.0
    assert crit_res.risk_band == "critical"
    assert crit_res.recommendation == "temporary_lock"
    assert "MATCHED_CONFIRMED_PATTERN" in crit_res.reason_codes
    assert "SHARED_SUSPICIOUS_IP" in crit_res.reason_codes
    assert "MULTI_AGENT_CORROBORATION" in crit_res.reason_codes
