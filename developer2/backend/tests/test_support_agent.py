"""Unit and API integration tests for the deterministic Support Agent."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.agents.common import dedupe_signals_for_event
from app.agents.support_agent import (
    SupportAgent,
    SupportAgentConfig,
    SupportContext,
)
from app.schemas.contracts import (
    AgentId,
    EventContract,
    RecommendedAction,
    RelatedEntityType,
    SignalContract,
    SignalSeverity,
)
from app.schemas.schema_validator import validate_against_contract_schema


def _make_support_event(
    *,
    event_id: str = "evt_sup_001",
    account_id: str = "acct_sup_001",
    event_type: str = "support_ticket",
    event_timestamp: str = "2026-12-05T15:00:00Z",
    channel: str = "support_portal",
    device_id: str | None = "dev_sup_01",
    ip_address: str | None = "198.51.100.20",
    attributes: dict[str, Any] | None = None,
) -> EventContract:
    return EventContract(
        event_id=event_id,
        account_id=account_id,
        event_type=event_type,
        event_timestamp=event_timestamp,
        channel=channel,
        device_id=device_id,
        ip_address=ip_address,
        attributes=attributes if attributes is not None else {},
    )


def _assert_support_signals_valid(signals: list[SignalContract]) -> None:
    allowed_entities = {str(e) for e in RelatedEntityType}
    allowed_actions = {str(a) for a in RecommendedAction}
    allowed_severities = {str(s) for s in SignalSeverity}

    for sig in signals:
        assert str(sig.agent_id) == str(AgentId.SUPPORT_AGENT)
        assert 0.0 <= sig.confidence <= 1.0
        assert str(sig.severity) in allowed_severities
        assert str(sig.recommended_action) in allowed_actions
        for ent in sig.related_entities:
            assert str(ent.entity_type) in allowed_entities
        dumped = sig.model_dump(mode="json")
        assert dumped["observed_at"].endswith("Z")
        SignalContract.model_validate(dumped)
        validate_against_contract_schema("signal", dumped)


def test_normal_support_ticket_emits_no_signals() -> None:
    agent = SupportAgent()
    event = _make_support_event(
        attributes={
            "support_ticket_id": "tkt_101",
            "support_channel": "support_portal",
            "request_type": "general_inquiry",
        }
    )
    ctx = SupportContext(
        established_support_channels=["support_portal"],
        known_device_ids=["dev_sup_01"],
        known_ip_addresses=["198.51.100.20"],
    )
    assert agent.analyze(event, context=ctx) == []


def test_repeated_recovery_requests_triggers_signal() -> None:
    agent = SupportAgent(
        SupportAgentConfig(recovery_window_minutes=30, recovery_count_threshold=3)
    )
    r1 = _make_support_event(
        event_id="evt_rec_1",
        event_type="password_reset",
        event_timestamp="2026-12-05T14:40:00Z",
    )
    r2 = _make_support_event(
        event_id="evt_rec_2",
        event_type="password_reset",
        event_timestamp="2026-12-05T14:50:00Z",
    )
    r3 = _make_support_event(
        event_id="evt_rec_3",
        event_type="password_reset",
        event_timestamp="2026-12-05T15:00:00Z",
    )
    signals = agent.analyze(r3, context=SupportContext(recent_support_events=[r1, r2]))
    assert [s.signal_type for s in signals] == ["support_repeated_recovery_requests"]
    ev_keys = {ev.key: ev.value for ev in signals[0].evidence}
    assert ev_keys["recovery_request_count"] == 3
    assert ev_keys["recovery_window_minutes"] == 30
    assert "evt_rec_1" in str(ev_keys["related_event_ids"])
    _assert_support_signals_valid(signals)


def test_recovery_requests_below_threshold_and_outside_window() -> None:
    agent = SupportAgent(
        SupportAgentConfig(recovery_window_minutes=30, recovery_count_threshold=3)
    )
    r1 = _make_support_event(
        event_id="evt_rec_1",
        event_type="password_reset",
        event_timestamp="2026-12-05T14:50:00Z",
    )
    r_old = _make_support_event(
        event_id="evt_rec_old",
        event_type="password_reset",
        event_timestamp="2026-12-05T13:00:00Z",
    )
    current = _make_support_event(
        event_id="evt_rec_now",
        event_type="password_reset",
        event_timestamp="2026-12-05T15:00:00Z",
    )
    assert agent.analyze(current, context=SupportContext(recent_support_events=[r1, r_old])) == []


def test_suspicious_channel_change_with_and_without_context() -> None:
    agent = SupportAgent()
    event = _make_support_event(
        channel="web",
        device_id="dev_new_99",
        ip_address="203.0.113.99",
        attributes={"support_channel": "phone_ivrs", "request_type": "phone_change"},
    )
    # Without historical context -> must not flag
    assert agent.analyze(event, context=None) == []

    # With historical context -> flags channel/device/IP anomaly
    ctx = SupportContext(
        established_support_channels=["support_portal"],
        known_device_ids=["dev_sup_01"],
        known_ip_addresses=["198.51.100.20"],
    )
    signals = agent.analyze(event, context=ctx)
    assert [s.signal_type for s in signals] == ["support_channel_change_anomaly"]
    _assert_support_signals_valid(signals)


@pytest.mark.parametrize(
    "flag_name",
    [
        "urgent_access_request",
        "bypass_mfa_requested",
        "identity_verification_failed",
        "agent_impersonation_reported",
        "recovery_code_requested",
    ],
)
def test_social_engineering_indicators(flag_name: str) -> None:
    agent = SupportAgent()
    event = _make_support_event(
        attributes={"support_ticket_id": "tkt_se_1", flag_name: True}
    )
    signals = agent.analyze(event)
    assert [s.signal_type for s in signals] == ["support_social_engineering_indicators"]
    assert any(
        ev.key == "indicators" and flag_name in str(ev.value)
        for ev in signals[0].evidence
    )
    assert any(
        str(ent.entity_type) == "ticket" and ent.entity_id == "tkt_se_1"
        for ent in signals[0].related_entities
    )
    _assert_support_signals_valid(signals)


def test_mfa_fatigue_repeated_below_threshold_and_outside_window() -> None:
    agent = SupportAgent(
        SupportAgentConfig(mfa_fatigue_window_minutes=10, mfa_fatigue_count_threshold=5)
    )
    in_window = [
        _make_support_event(
            event_id=f"evt_mfa_{i}",
            event_type="mfa_challenge",
            event_timestamp=f"2026-12-05T14:5{i}:00Z",
        )
        for i in range(1, 5)
    ]
    outside_window = _make_support_event(
        event_id="evt_mfa_old",
        event_type="mfa_challenge",
        event_timestamp="2026-12-05T14:30:00Z",
    )
    current = _make_support_event(
        event_id="evt_mfa_5",
        event_type="mfa_challenge",
        event_timestamp="2026-12-05T15:00:00Z",
    )

    # 4 prior in window + current = 5 -> triggers
    signals = agent.analyze(
        current,
        context=SupportContext(recent_mfa_events=[*in_window, outside_window]),
    )
    assert [s.signal_type for s in signals] == ["support_mfa_fatigue"]
    _assert_support_signals_valid(signals)

    # Below threshold (only 3 prior + current = 4) -> does not trigger
    assert (
        agent.analyze(
            current,
            context=SupportContext(recent_mfa_events=[*in_window[:3], outside_window]),
        )
        == []
    )


def test_support_combinations_failed_verif_bypass_and_channel_recovery() -> None:
    agent = SupportAgent()

    # 1. Failed verification + password reset
    prior_failed = _make_support_event(
        event_id="evt_fail_verif",
        event_type="support_ticket",
        event_timestamp="2026-12-05T14:45:00Z",
        attributes={"identity_verification_failed": True},
    )
    reset_evt = _make_support_event(
        event_id="evt_reset_after",
        event_type="password_reset",
        event_timestamp="2026-12-05T15:00:00Z",
    )
    sigs_1 = agent.analyze(reset_evt, context=SupportContext(recent_support_events=[prior_failed]))
    assert "support_high_risk_combination" in [s.signal_type for s in sigs_1]
    _assert_support_signals_valid(sigs_1)

    # 2. MFA bypass + recovery request
    bypass_evt = _make_support_event(
        event_id="evt_bypass_rec",
        event_type="support_ticket",
        event_timestamp="2026-12-05T15:00:00Z",
        attributes={"bypass_mfa_requested": True, "request_type": "account_recovery"},
    )
    sigs_2 = agent.analyze(bypass_evt)
    assert [s.signal_type for s in sigs_2] == [
        "support_social_engineering_indicators",
        "support_high_risk_combination",
    ]
    assert sigs_2[1].severity == "critical"
    _assert_support_signals_valid(sigs_2)

    # 3. Repeated recovery + new channel/device combination + stable ordering + determinism
    r1 = _make_support_event(
        event_id="evt_rc_1",
        event_type="password_reset",
        event_timestamp="2026-12-05T14:40:00Z",
    )
    r2 = _make_support_event(
        event_id="evt_rc_2",
        event_type="password_reset",
        event_timestamp="2026-12-05T14:50:00Z",
    )
    r3 = _make_support_event(
        event_id="evt_rc_3",
        event_type="password_reset",
        event_timestamp="2026-12-05T15:00:00Z",
        device_id="dev_attacker_99",
    )
    ctx_3 = SupportContext(
        recent_support_events=[r1, r2],
        known_device_ids=["dev_sup_01"],
    )
    run_a = agent.analyze(r3, context=ctx_3)
    run_b = agent.analyze(r3, context=ctx_3)
    assert [s.signal_type for s in run_a] == [
        "support_repeated_recovery_requests",
        "support_channel_change_anomaly",
        "support_high_risk_combination",
    ]
    assert [s.model_dump(mode="json") for s in run_a] == [
        s.model_dump(mode="json") for s in run_b
    ]
    assert len(dedupe_signals_for_event(run_a + run_a)) == len(run_a)
    _assert_support_signals_valid(run_a)


def test_missing_optional_attributes_does_not_crash() -> None:
    agent = SupportAgent()
    minimal_evt = _make_support_event(device_id=None, ip_address=None, attributes={})
    assert agent.analyze(minimal_evt, context=None) == []


def test_support_api_endpoint_valid_and_invalid_payloads(client: TestClient) -> None:
    payload = {
        "event": {
            "event_id": "evt_api_sup_01",
            "account_id": "acct_api_sup_01",
            "event_type": "support_ticket",
            "event_timestamp": "2026-12-05T16:00:00Z",
            "channel": "support_portal",
            "device_id": "dev_api_sup_new",
            "ip_address": "203.0.113.50",
            "attributes": {
                "support_ticket_id": "tkt_api_900",
                "request_type": "account_recovery",
                "bypass_mfa_requested": True,
                "urgent_access_request": True,
            },
        },
        "context": {
            "known_device_ids": ["dev_api_sup_known"],
        },
    }
    resp = client.post("/api/v1/agents/support/analyze", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["event_id"] == "evt_api_sup_01"
    assert body["signal_count"] == 3
    assert body["triggered_rules"] == [
        "support_channel_change_anomaly",
        "support_social_engineering_indicators",
        "support_high_risk_combination",
    ]
    for sig_dict in body["signals"]:
        SignalContract.model_validate(sig_dict)
        validate_against_contract_schema("signal", sig_dict)

    # Invalid event contract (extra forbidden field)
    bad_event_resp = client.post(
        "/api/v1/agents/support/analyze",
        json={"event": {**payload["event"], "ground_truth": "attack"}},
    )
    assert bad_event_resp.status_code == 422

    # Invalid context value (negative recent_mfa_count)
    bad_ctx_resp = client.post(
        "/api/v1/agents/support/analyze",
        json={"event": payload["event"], "context": {"recent_mfa_count": -3}},
    )
    assert bad_ctx_resp.status_code == 422
