"""Unit tests for the signal correlation engine."""

from __future__ import annotations

from app.schemas.contracts import RelatedEntity, SignalContract, SignalEvidence
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    PatternProvenance,
    RelatedPatternIdentifiers,
)
from app.services.correlation import CorrelationConfig, CorrelationEngine


def _sig(
    signal_id: str,
    account_id: str = "acct_1",
    agent_id: str = "login_agent",
    ts: str = "2026-12-05T10:00:00Z",
    device_id: str | None = None,
    ip_address: str | None = None,
    extra_entities: list[RelatedEntity] | None = None,
    confidence: float = 0.8,
) -> SignalContract:
    entities: list[RelatedEntity] = []
    if account_id:
        entities.append(
            RelatedEntity(entity_type="account", entity_id=account_id, relationship="target")
        )
    if device_id:
        entities.append(
            RelatedEntity(entity_type="device", entity_id=device_id, relationship="device")
        )
    if ip_address:
        entities.append(
            RelatedEntity(entity_type="ip_address", entity_id=ip_address, relationship="ip")
        )
    if extra_entities:
        entities.extend(extra_entities)

    return SignalContract(
        signal_id=signal_id,
        agent_id=agent_id,
        account_id=account_id,
        event_id=f"evt_{signal_id}",
        signal_type="test_signal",
        severity="medium",
        confidence=confidence,
        observed_at=ts,
        evidence=[SignalEvidence(key="k", value=1, description="test evidence")],
        related_entities=entities,
        recommended_action="monitor",
    )


def test_correlate_by_account_device_ip_and_multiple_dimensions() -> None:
    engine = CorrelationEngine(CorrelationConfig(window_minutes=60))
    s1 = _sig(
        "s1",
        account_id="acct_A",
        agent_id="login_agent",
        ts="2026-12-05T10:00:00Z",
        device_id="dev_shared",
        ip_address="198.51.100.10",
    )
    s2 = _sig(
        "s2",
        account_id="acct_A",
        agent_id="device_agent",
        ts="2026-12-05T10:15:00Z",
        device_id="dev_shared",
        ip_address="198.51.100.10",
    )
    # Different account, but shares same device + IP within window!
    s3 = _sig(
        "s3",
        account_id="acct_B",
        agent_id="device_agent",
        ts="2026-12-05T10:30:00Z",
        device_id="dev_shared",
        ip_address="203.0.113.99",
    )
    # Different account, shares only IP with s1 within window!
    s4 = _sig(
        "s4",
        account_id="acct_C",
        agent_id="login_agent",
        ts="2026-12-05T10:40:00Z",
        ip_address="198.51.100.10",
    )

    result = engine.correlate([s1, s2, s3, s4])
    assert len(result.candidates) == 1
    cand = result.candidates[0]
    assert cand.source_signal_ids == ["s1", "s2", "s3", "s4"]
    assert set(cand.correlation_dimensions) >= {"same_account", "same_device", "same_ip"}
    assert cand.verification_status == "unverified"
    assert cand.account_id is None  # spans multiple accounts


def test_correlation_time_window_boundary_and_unrelated_signals() -> None:
    engine = CorrelationEngine(CorrelationConfig(window_minutes=30))
    # Same account, separated by 31 minutes -> outside 30m window -> NOT grouped.
    s_early = _sig("s_early", account_id="acct_X", ts="2026-12-05T10:00:00Z")
    s_late = _sig("s_late", account_id="acct_X", ts="2026-12-05T10:31:00Z")
    # Completely unrelated account/device/IP at same timestamp -> NOT grouped.
    s_other = _sig(
        "s_other",
        account_id="acct_Y",
        ts="2026-12-05T10:01:00Z",
        device_id="dev_y",
        ip_address="203.0.113.5",
    )

    res = engine.correlate([s_early, s_late, s_other])
    assert res.candidates == []
    assert set(res.uncorrelated_signal_ids) == {"s_early", "s_late", "s_other"}

    # Exact 30m boundary IS grouped.
    s_exact = _sig("s_exact", account_id="acct_X", ts="2026-12-05T10:30:00Z")
    res_bound = engine.correlate([s_early, s_exact, s_other])
    assert len(res_bound.candidates) == 1
    assert res_bound.candidates[0].source_signal_ids == ["s_early", "s_exact"]
    assert res_bound.uncorrelated_signal_ids == ["s_other"]


def test_correlation_missing_identifiers_duplicate_input_and_pattern_match() -> None:
    engine = CorrelationEngine(CorrelationConfig(window_minutes=60))
    # Missing device & IP on both, different accounts -> must NOT correlate.
    s_a = _sig("s_a", account_id="acct_1", device_id=None, ip_address=None)
    s_b = _sig("s_b", account_id="acct_2", device_id=None, ip_address=None)
    assert len(engine.correlate([s_a, s_b]).candidates) == 0

    # Duplicate signals are idempotent and produce same correlation_id.
    s_1 = _sig("s_1", account_id="acct_dup", device_id="dev_dup", ts="2026-12-05T10:00:00Z")
    s_2 = _sig(
        "s_2",
        account_id="acct_dup",
        agent_id="device_agent",
        device_id="dev_dup",
        ts="2026-12-05T10:05:00Z",
    )
    first = engine.correlate([s_1, s_2])
    second = engine.correlate([s_2, s_1, s_1, s_2])
    assert len(first.candidates) == 1
    assert first.candidates[0].correlation_id == second.candidates[0].correlation_id
    assert first.candidates[0].source_signal_ids == second.candidates[0].source_signal_ids

    # Confirmed pattern match elevates single matching signal into candidate with pattern dimension.
    pat = ConfirmedPatternMemoryRecord(
        pattern_id="pat_corr_1",
        pattern_type="known_bad_ip",
        description="Known hostile IP pattern",
        related_identifiers=RelatedPatternIdentifiers(ip_addresses=["203.0.113.50"]),
        source_signal_ids=["sig_old"],
        source_event_ids=["evt_old"],
        verification_method="deterministic_multi_agent_corroboration",
        provenance=PatternProvenance(
            verified_by="sentinelx_verification_service",
            rule_version="sentinelx-verify-v2.0",
            reason_codes=["MULTI_AGENT_CORROBORATED"],
            verified_at="2026-12-05T08:00:00Z",
        ),
        confidence=0.9,
        created_at="2026-12-05T08:00:00Z",
    )
    s_ip = _sig("s_ip", account_id="acct_clean", ip_address="203.0.113.50")
    pat_res = engine.correlate([s_ip], confirmed_patterns=[pat])
    assert len(pat_res.candidates) == 1
    assert "confirmed_pattern_match" in pat_res.candidates[0].correlation_dimensions
    assert pat_res.candidates[0].matched_pattern_ids == ["pat_corr_1"]
