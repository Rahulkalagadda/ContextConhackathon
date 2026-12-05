"""Unit tests for VerificationService and SentinelX-Confirmed-Patterns promotion rules."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.memory.mock_adapter import MockMemoryAdapter
from app.schemas.contracts import RelatedEntity, SignalContract, SignalEvidence
from app.schemas.intelligence import (
    ConfirmedPatternQuery,
    CorrelationCandidate,
    RawSignalMemoryRecord,
    RawSignalQuery,
)
from app.services.verification import VerificationService


def _sig(
    signal_id: str,
    agent_id: str,
    signal_type: str,
    severity: str,
    confidence: float,
    account_id: str = "acct_v1",
    device_id: str | None = "dev_v1",
    ip_address: str | None = "198.51.100.44",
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
        event_id=f"evt_{signal_id}",
        signal_type=signal_type,
        severity=severity,
        confidence=confidence,
        observed_at="2026-12-05T10:00:00Z",
        evidence=[SignalEvidence(key="detail", value="fixture", description="evidence")],
        related_entities=entities,
        recommended_action="step_up_mfa" if severity in {"high", "critical"} else "monitor",
    )


def _candidate(
    signals: list[SignalContract],
    matched_patterns: list[str] | None = None,
) -> CorrelationCandidate:
    return CorrelationCandidate(
        correlation_id="corr_verify_test",
        account_id="acct_v1",
        device_ids=["dev_v1"],
        ip_addresses=["198.51.100.44"],
        source_signal_ids=[s.signal_id for s in signals],
        source_event_ids=[s.event_id for s in signals],
        agent_ids=sorted({str(s.agent_id) for s in signals}),
        correlation_dimensions=["same_account", "same_device"],
        correlation_reasons=["Shared account and device within window"],
        matched_pattern_ids=matched_patterns or [],
        correlation_confidence=0.82,
        window_minutes=60,
        window_start=signals[0].observed_at,
        window_end=signals[-1].observed_at,
    )


def test_verified_candidate_creates_confirmed_pattern_idempotently(
    db_session: Session,
) -> None:
    adapter = MockMemoryAdapter(session=db_session)
    # Seed a raw provisional signal to prove it stays untouched.
    raw = RawSignalMemoryRecord(
        memory_id="mem_raw_v1",
        signal_id="sig_login_1",
        account_id="acct_v1",
        agent_id="login_agent",
        signal_type="login_success_after_failures",
        severity="high",
        confidence=0.88,
        evidence=[SignalEvidence(key="failures", value=3, description="3 prior failures")],
        related_entities=[
            RelatedEntity(entity_type="device", entity_id="dev_v1", relationship="d")
        ],
        observed_at="2026-12-05T10:00:00Z",
        source_event_ids=["evt_sig_login_1"],
    )
    adapter.write_raw_signal(raw)

    s1 = _sig("sig_login_1", "login_agent", "login_success_after_failures", "high", 0.88)
    s2 = _sig("sig_dev_2", "device_agent", "device_multi_account_reuse", "high", 0.84)
    cand = _candidate([s1, s2])

    svc = VerificationService()
    first = svc.verify(cand, [s1, s2], memory_adapter=adapter)
    assert first.outcome == "verified"
    assert first.created_new_pattern is True
    assert first.confirmed_pattern is not None
    assert first.confirmed_pattern.status == "verified"
    assert first.confirmed_pattern.source_signal_ids == ["sig_dev_2", "sig_login_1"]
    assert set(first.confirmed_pattern.source_event_ids) == {"evt_sig_login_1", "evt_sig_dev_2"}
    assert first.confirmed_pattern.provenance.correlation_id == "corr_verify_test"

    # Original raw signal remains provisional and unchanged.
    raw_after = adapter.search_raw_signals(RawSignalQuery(account_id="acct_v1"))
    assert len(raw_after) == 1
    assert raw_after[0].status == "provisional"

    # Repeated verification does NOT create duplicate confirmed patterns.
    second = svc.verify(cand, [s1, s2], memory_adapter=adapter)
    assert second.outcome == "verified"
    assert second.created_new_pattern is False
    assert second.confirmed_pattern is not None
    assert second.confirmed_pattern.pattern_id == first.confirmed_pattern.pattern_id
    assert len(adapter.search_confirmed_patterns(ConfirmedPatternQuery())) == 1


def test_provisional_rejected_and_insufficient_do_not_create_patterns(
    db_session: Session,
) -> None:
    adapter = MockMemoryAdapter(session=db_session)
    svc = VerificationService()

    # 1. Rejected: low-severity benign novelty only.
    s_low_ip = _sig("sig_low_ip", "login_agent", "login_unfamiliar_ip", "low", 0.45)
    s_low_dev = _sig("sig_low_dev", "device_agent", "device_first_seen", "low", 0.42)
    rej = svc.verify(
        _candidate([s_low_ip, s_low_dev]),
        [s_low_ip, s_low_dev],
        memory_adapter=adapter,
    )
    assert rej.outcome == "rejected"
    assert rej.confirmed_pattern is None
    assert "BENIGN_NOVELTY_ONLY" in rej.reason_codes

    # 2. Insufficient evidence: single uncorroborated medium signal.
    s_single = _sig("sig_single", "login_agent", "multiple_failed_login_attempts", "medium", 0.72)
    insuff = svc.verify(_candidate([s_single]), [s_single], memory_adapter=adapter)
    assert insuff.outcome == "insufficient_evidence"
    assert insuff.confirmed_pattern is None

    # 3. Provisional: two signals from same agent with moderate confidence below threshold.
    s_mod_1 = _sig("sig_m1", "login_agent", "multiple_failed_login_attempts", "medium", 0.60)
    s_mod_2 = _sig("sig_m2", "login_agent", "login_unusual_hour", "low", 0.45)
    prov = svc.verify(_candidate([s_mod_1, s_mod_2]), [s_mod_1, s_mod_2], memory_adapter=adapter)
    assert prov.outcome == "provisional"
    assert prov.confirmed_pattern is None

    # Confirm zero confirmed patterns were created across all three non-verified cases.
    assert adapter.search_confirmed_patterns(ConfirmedPatternQuery()) == []
