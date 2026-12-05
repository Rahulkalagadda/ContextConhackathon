"""Unit tests for Login Agent and Device Agent deterministic rules and edge cases."""

from __future__ import annotations

from app.agents import DeviceAgent, DeviceAgentConfig, LoginAgent, LoginAgentConfig
from app.schemas.contracts import EventContract, RelatedEntity, SignalContract, SignalEvidence
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    PatternProvenance,
    RelatedPatternIdentifiers,
)


def _evt(
    event_id: str,
    account_id: str = "acct_u1",
    event_type: str = "login_attempt",
    ts: str = "2026-12-05T10:00:00Z",
    device_id: str | None = "dev_u1",
    ip_address: str | None = "198.51.100.1",
    attributes: dict | None = None,
) -> EventContract:
    return EventContract(
        event_id=event_id,
        account_id=account_id,
        event_type=event_type,
        event_timestamp=ts,
        channel="web",
        device_id=device_id,
        ip_address=ip_address,
        attributes=attributes or {"outcome": "success"},
    )


def test_login_agent_normal_baseline_emits_no_alerts() -> None:
    agent = LoginAgent()
    history = [
        _evt("e1", ts="2026-12-01T10:00:00Z"),
        _evt("e2", ts="2026-12-02T10:15:00Z"),
    ]
    current = _evt("e3", ts="2026-12-03T10:30:00Z")
    assert agent.analyze(current, history=history) == []

    # First-ever event with no history must not generate false-positive novelty alerts.
    assert agent.analyze(_evt("e_first")) == []


def test_login_agent_failed_burst_and_success_after_failures() -> None:
    agent = LoginAgent(LoginAgentConfig(failed_login_threshold=3, failed_window_minutes=15))
    history = [
        _evt("e_f1", ts="2026-12-05T10:00:00Z", attributes={"outcome": "failure"}),
        _evt("e_f2", ts="2026-12-05T10:03:00Z", attributes={"outcome": "failure"}),
    ]
    # 2 total failures: below threshold 3 -> no burst signal.
    assert agent.analyze(history[1], history=[history[0]]) == []

    # 3rd failure within window triggers multiple_failed_login_attempts.
    third_fail = _evt("e_f3", ts="2026-12-05T10:06:00Z", attributes={"outcome": "failure"})
    signals_f3 = agent.analyze(third_fail, history=history)
    assert [s.signal_type for s in signals_f3] == ["multiple_failed_login_attempts"]
    assert signals_f3[0].event_id == "e_f3"

    # Success immediately after 3 failures triggers login_success_after_failures.
    success_evt = _evt("e_s4", ts="2026-12-05T10:07:00Z", attributes={"outcome": "success"})
    signals_s4 = agent.analyze(success_evt, history=[*history, third_fail])
    assert any(s.signal_type == "login_success_after_failures" for s in signals_s4)

    # Failure outside 15m window does NOT trigger.
    old_history = [
        _evt("e_old1", ts="2026-12-05T09:00:00Z", attributes={"outcome": "failure"}),
        _evt("e_old2", ts="2026-12-05T09:05:00Z", attributes={"outcome": "failure"}),
    ]
    late_fail = _evt("e_late3", ts="2026-12-05T10:00:00Z", attributes={"outcome": "failure"})
    assert agent.analyze(late_fail, history=old_history) == []


def test_login_agent_unfamiliar_ip_device_geo_and_unusual_hour() -> None:
    agent = LoginAgent(
        LoginAgentConfig(
            geo_window_minutes=120,
            min_history_for_time_baseline=4,
            unusual_hour_margin_hours=4,
        )
    )
    history = [
        _evt(
            "e_h1",
            ts="2026-12-01T14:00:00Z",
            attributes={"outcome": "success", "geo_country": "US", "location_reliable": True},
        ),
        _evt(
            "e_h2",
            ts="2026-12-02T14:00:00Z",
            attributes={"outcome": "success", "geo_country": "US", "location_reliable": True},
        ),
        _evt(
            "e_h3",
            ts="2026-12-03T14:00:00Z",
            attributes={"outcome": "success", "geo_country": "US", "location_reliable": True},
        ),
        _evt(
            "e_h4",
            ts="2026-12-05T14:00:00Z",
            attributes={"outcome": "success", "geo_country": "US", "location_reliable": True},
        ),
    ]

    # New IP + new device + reliable geo shift (US -> DE within 45m).
    suspicious = _evt(
        "e_cur",
        ts="2026-12-05T14:45:00Z",
        device_id="dev_new",
        ip_address="203.0.113.55",
        attributes={"outcome": "success", "geo_country": "DE", "location_reliable": True},
    )
    sigs = agent.analyze(suspicious, history=history)
    sig_types = {s.signal_type: s for s in sigs}
    assert "login_unfamiliar_ip" in sig_types
    assert sig_types["login_unfamiliar_ip"].severity == "low"
    assert sig_types["login_unfamiliar_ip"].recommended_action == "monitor"
    assert "login_unfamiliar_device" in sig_types
    assert sig_types["login_unfamiliar_device"].severity == "low"
    assert "login_geo_inconsistency" in sig_types
    assert sig_types["login_geo_inconsistency"].severity == "high"

    # Unreliable location must NOT emit geo inconsistency.
    unreliable = _evt(
        "e_unrel",
        ts="2026-12-05T14:45:00Z",
        attributes={"outcome": "success", "geo_country": "DE", "location_reliable": False},
    )
    unrel_types = {s.signal_type for s in agent.analyze(unreliable, history=history)}
    assert "login_geo_inconsistency" not in unrel_types

    # Unusual UTC hour check (03:00 vs established 14:00 hours).
    off_hour = _evt("e_offhr", ts="2026-12-06T03:00:00Z")
    off_types = {s.signal_type for s in agent.analyze(off_hour, history=history)}
    assert "login_unusual_hour" in off_types

    # Deduplication prevents duplicate signal emission for same event + rule.
    deduped = agent.analyze(suspicious, history=history, existing_signals=sigs)
    assert deduped == []


def test_device_agent_rules_and_false_positive_prevention() -> None:
    agent = DeviceAgent(
        DeviceAgentConfig(
            multi_account_threshold=2,
            rapid_device_change_threshold=2,
            rapid_device_window_minutes=30,
        )
    )

    # Missing device_id / fingerprint safely produces 0 signals.
    assert agent.analyze(_evt("e_nodev", device_id=None, attributes={"outcome": "success"})) == []

    # First login on a brand new account with no prior devices does NOT trigger malicious alert.
    assert agent.analyze(_evt("e_clean_first", device_id="dev_clean_1")) == []

    # Account with prior device seeing a brand new device gets low-severity monitor only.
    acct_hist = [
        _evt(
            "e_base",
            account_id="acct_d1",
            device_id="dev_old",
            ts="2026-12-05T08:00:00Z",
            attributes={"device_fingerprint": "fp_old"},
        )
    ]
    new_dev_evt = _evt(
        "e_newdev",
        account_id="acct_d1",
        event_type="device_change",
        device_id="dev_new",
        ts="2026-12-05T09:00:00Z",
        attributes={"device_fingerprint": "fp_new"},
    )
    first_seen_sigs = agent.analyze(new_dev_evt, account_history=acct_hist)
    assert [s.signal_type for s in first_seen_sigs] == ["device_first_seen"]
    assert first_seen_sigs[0].severity == "low"

    # Fingerprint mismatch on existing device_id.
    fp_drift_evt = _evt(
        "e_fp",
        account_id="acct_d1",
        device_id="dev_old",
        ts="2026-12-05T09:10:00Z",
        attributes={"device_fingerprint": "fp_tampered"},
    )
    fp_sigs = agent.analyze(fp_drift_evt, account_history=acct_hist)
    assert "device_fingerprint_mismatch" in {s.signal_type for s in fp_sigs}

    # Multi-account reuse, rapid device switching, prior signal, and pattern match.
    global_hist = [
        _evt(
            "e_other_acct",
            account_id="acct_other",
            device_id="dev_shared",
            ts="2026-12-05T08:30:00Z",
        )
    ]
    rapid_hist = [
        _evt(
            "e_dc1",
            account_id="acct_d1",
            event_type="device_change",
            device_id="dev_mid_1",
            ts="2026-12-05T09:40:00Z",
        )
    ]
    prior_suspicious = [
        SignalContract(
            signal_id="sig_prior_bad",
            agent_id="login_agent",
            account_id="acct_other",
            event_id="e_other_acct",
            signal_type="multiple_failed_login_attempts",
            severity="high",
            confidence=0.88,
            observed_at="2026-12-05T08:31:00Z",
            evidence=[SignalEvidence(key="k", value=1, description="prior")],
            related_entities=[
                RelatedEntity(
                    entity_type="device",
                    entity_id="dev_shared",
                    relationship="event_device",
                )
            ],
            recommended_action="step_up_mfa",
        )
    ]
    confirmed_patterns = [
        ConfirmedPatternMemoryRecord(
            pattern_id="pat_bad_dev",
            pattern_type="device_farm_ato",
            description="Known fraudulent shared device.",
            related_identifiers=RelatedPatternIdentifiers(device_ids=["dev_shared"]),
            source_signal_ids=["sig_prior_bad"],
            source_event_ids=["e_other_acct"],
            verification_method="deterministic_multi_agent_corroboration",
            provenance=PatternProvenance(
                verified_by="sentinelx_verification_service",
                rule_version="sentinelx-verify-v2.0",
                reason_codes=["MULTI_AGENT_CORROBORATED"],
                verified_at="2026-12-05T08:35:00Z",
            ),
            confidence=0.92,
            created_at="2026-12-05T08:35:00Z",
        )
    ]
    multi_evt = _evt(
        "e_multi",
        account_id="acct_d1",
        event_type="device_change",
        device_id="dev_shared",
        ts="2026-12-05T09:50:00Z",
    )
    all_sigs = agent.analyze(
        multi_evt,
        account_history=[*acct_hist, *rapid_hist],
        global_history=global_hist,
        confirmed_patterns=confirmed_patterns,
        prior_suspicious_signals=prior_suspicious,
    )
    all_types = {s.signal_type for s in all_sigs}
    assert {
        "device_first_seen",
        "device_multi_account_reuse",
        "device_suspicious_reuse",
        "rapid_device_switching",
        "device_confirmed_pattern_match",
    }.issubset(all_types)

    # Deduplication prevents duplicate emission on repeated analyze call.
    assert (
        agent.analyze(
            multi_evt,
            account_history=[*acct_hist, *rapid_hist],
            global_history=global_hist,
            confirmed_patterns=confirmed_patterns,
            prior_suspicious_signals=prior_suspicious,
            existing_signals=all_sigs,
        )
        == []
    )
