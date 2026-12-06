"""Unit and API integration tests for the deterministic Transaction Agent."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.agents.common import dedupe_signals_for_event
from app.agents.transaction_agent import (
    TransactionAgent,
    TransactionAgentConfig,
    TransactionContext,
)
from app.schemas.contracts import (
    AgentId,
    EventContract,
    RecommendedAction,
    RelatedEntityType,
    SignalContract,
    SignalEvidence,
    SignalSeverity,
)
from app.schemas.schema_validator import validate_against_contract_schema


def _make_tx_event(
    *,
    event_id: str = "evt_tx_100",
    account_id: str = "acct_100",
    event_timestamp: str = "2026-12-05T12:00:00Z",
    amount: Any = 120.0,
    currency: str | None = "USD",
    beneficiary_id: str | None = "ben_known_1",
    extra_attrs: dict[str, Any] | None = None,
    device_id: str | None = "dev_100",
    ip_address: str | None = "198.51.100.10",
) -> EventContract:
    attrs: dict[str, Any] = {}
    if amount is not None:
        attrs["amount"] = amount
    if currency is not None:
        attrs["currency"] = currency
    if beneficiary_id is not None:
        attrs["beneficiary_id"] = beneficiary_id
    if extra_attrs:
        attrs.update(extra_attrs)

    return EventContract(
        event_id=event_id,
        account_id=account_id,
        event_type="transaction_initiated",
        event_timestamp=event_timestamp,
        channel="web",
        device_id=device_id,
        ip_address=ip_address,
        attributes=attrs,
    )


def _assert_signals_valid(signals: list[SignalContract]) -> None:
    allowed_entities = {str(e) for e in RelatedEntityType}
    allowed_actions = {str(a) for a in RecommendedAction}
    allowed_severities = {str(s) for s in SignalSeverity}

    for sig in signals:
        assert str(sig.agent_id) == str(AgentId.TRANSACTION_AGENT)
        assert 0.0 <= sig.confidence <= 1.0
        assert str(sig.severity) in allowed_severities
        assert str(sig.recommended_action) in allowed_actions
        for ent in sig.related_entities:
            assert str(ent.entity_type) in allowed_entities
        dumped = sig.model_dump(mode="json")
        assert dumped["observed_at"].endswith("Z")
        SignalContract.model_validate(dumped)
        validate_against_contract_schema("signal", dumped)


def test_normal_transaction_emits_no_signals() -> None:
    agent = TransactionAgent()
    event = _make_tx_event(amount=150.0, beneficiary_id="ben_known_1")
    ctx = TransactionContext(
        baseline_avg_amount=Decimal("120.00"),
        known_beneficiaries=["ben_known_1", "ben_known_2"],
    )
    signals = agent.analyze(event, context=ctx)
    assert signals == []


def test_amount_above_absolute_threshold() -> None:
    agent = TransactionAgent(TransactionAgentConfig(absolute_amount_threshold=Decimal("2500.00")))
    event = _make_tx_event(amount="3200.50")
    signals = agent.analyze(event)
    assert [s.signal_type for s in signals] == ["transaction_unusual_amount"]
    assert signals[0].account_id == event.account_id
    assert signals[0].event_id == event.event_id
    _assert_signals_valid(signals)


def test_amount_above_account_baseline_multiplier() -> None:
    agent = TransactionAgent(
        TransactionAgentConfig(
            absolute_amount_threshold=Decimal("10000.00"),
            baseline_multiplier=Decimal("3.0"),
            min_baseline_amount=Decimal("100.00"),
        )
    )
    event = _make_tx_event(amount=450.0)
    ctx = TransactionContext(baseline_avg_amount=Decimal("100.00"))
    signals = agent.analyze(event, context=ctx)
    assert [s.signal_type for s in signals] == ["transaction_unusual_amount"]
    _assert_signals_valid(signals)


def test_missing_historical_baseline_does_not_crash_or_overflag() -> None:
    agent = TransactionAgent()
    event = _make_tx_event(amount=300.0, beneficiary_id="ben_any")
    signals = agent.analyze(event, context=None)
    assert signals == []


def test_rapid_repeated_transactions_triggers_velocity_spike() -> None:
    agent = TransactionAgent(
        TransactionAgentConfig(velocity_count_threshold=3, velocity_window_minutes=15)
    )
    prior_1 = _make_tx_event(event_id="evt_tx_01", event_timestamp="2026-12-05T11:50:00Z")
    prior_2 = _make_tx_event(event_id="evt_tx_02", event_timestamp="2026-12-05T11:55:00Z")
    current = _make_tx_event(event_id="evt_tx_03", event_timestamp="2026-12-05T12:00:00Z")

    signals = agent.analyze(
        current,
        context=TransactionContext(recent_transactions=[prior_1, prior_2]),
    )
    assert [s.signal_type for s in signals] == ["transaction_velocity_spike"]
    _assert_signals_valid(signals)


def test_transactions_outside_velocity_window_ignored() -> None:
    agent = TransactionAgent(
        TransactionAgentConfig(velocity_count_threshold=3, velocity_window_minutes=15)
    )
    old_1 = _make_tx_event(event_id="evt_old_1", event_timestamp="2026-12-05T10:00:00Z")
    old_2 = _make_tx_event(event_id="evt_old_2", event_timestamp="2026-12-05T11:30:00Z")
    current = _make_tx_event(event_id="evt_tx_now", event_timestamp="2026-12-05T12:00:00Z")

    signals = agent.analyze(
        current,
        context=TransactionContext(recent_transactions=[old_1, old_2]),
    )
    assert signals == []


def test_new_beneficiary_vs_known_beneficiary() -> None:
    agent = TransactionAgent()
    event_new = _make_tx_event(beneficiary_id="ben_brand_new")
    ctx = TransactionContext(known_beneficiaries=["ben_known_1"])

    new_signals = agent.analyze(event_new, context=ctx)
    assert [s.signal_type for s in new_signals] == ["transaction_new_beneficiary"]
    assert any(
        ev.key == "beneficiary_id" and ev.value == "ben_brand_new"
        for ev in new_signals[0].evidence
    )
    _assert_signals_valid(new_signals)

    event_known = _make_tx_event(beneficiary_id="ben_known_1")
    assert agent.analyze(event_known, context=ctx) == []


def test_transaction_after_suspicious_activity() -> None:
    agent = TransactionAgent()
    prior_sig = SignalContract(
        signal_id="sig_login_01",
        agent_id="login_agent",
        account_id="acct_100",
        event_id="evt_login_01",
        signal_type="login_success_after_failures",
        severity="high",
        confidence=0.88,
        observed_at="2026-12-05T11:45:00Z",
        evidence=[
            SignalEvidence(
                key="failed_attempts",
                value=4,
                description="4 failed logins before success.",
            )
        ],
        related_entities=[
            {"entity_type": "account", "entity_id": "acct_100", "relationship": "target_account"},
            {"entity_type": "ip_address", "entity_id": "203.0.113.77", "relationship": "source_ip"},
        ],
        recommended_action="step_up_mfa",
    )
    current = _make_tx_event(event_timestamp="2026-12-05T12:00:00Z")
    signals = agent.analyze(
        current,
        context=TransactionContext(prior_suspicious_signals=[prior_sig]),
    )
    assert [s.signal_type for s in signals] == ["transaction_after_suspicious_activity"]
    _assert_signals_valid(signals)


def test_transaction_after_password_reset() -> None:
    agent = TransactionAgent()
    reset_evt = EventContract(
        event_id="evt_reset_01",
        account_id="acct_100",
        event_type="password_reset",
        event_timestamp="2026-12-05T11:40:00Z",
        channel="web",
        device_id="dev_100",
        ip_address="198.51.100.10",
        attributes={"method": "email_link"},
    )
    current = _make_tx_event(event_timestamp="2026-12-05T12:00:00Z")
    signals = agent.analyze(
        current,
        context=TransactionContext(recent_events=[reset_evt]),
    )
    assert [s.signal_type for s in signals] == ["transaction_high_risk_combination"]
    _assert_signals_valid(signals)


def test_new_beneficiary_plus_high_amount_combination_and_stable_ordering() -> None:
    agent = TransactionAgent()
    event = _make_tx_event(amount=4200.0, beneficiary_id="ben_unseen_99")
    ctx = TransactionContext(known_beneficiaries=["ben_known_1"])

    signals_run1 = agent.analyze(event, context=ctx)
    signals_run2 = agent.analyze(event, context=ctx)

    expected_order = [
        "transaction_unusual_amount",
        "transaction_new_beneficiary",
        "transaction_high_risk_combination",
    ]
    assert [s.signal_type for s in signals_run1] == expected_order
    assert [s.model_dump(mode="json") for s in signals_run1] == [
        s.model_dump(mode="json") for s in signals_run2
    ]
    _assert_signals_valid(signals_run1)


def test_duplicate_signal_prevention() -> None:
    agent = TransactionAgent()
    event = _make_tx_event(amount=5000.0)
    signals = agent.analyze(event)
    deduped = dedupe_signals_for_event(signals + signals)
    assert len(deduped) == len(signals)


@pytest.mark.parametrize(
    "bad_amount",
    [None, "", "not-a-number", True, "NaN", "Infinity", -500.0, "-10.50"],
)
def test_missing_invalid_and_negative_amounts_do_not_crash(bad_amount: Any) -> None:
    agent = TransactionAgent()
    event = _make_tx_event(amount=bad_amount, currency=None, beneficiary_id=None)
    signals = agent.analyze(event)
    assert signals == []


def test_transaction_api_endpoint_valid_and_invalid_contracts(client: TestClient) -> None:
    payload = {
        "event": {
            "event_id": "evt_api_tx_01",
            "account_id": "acct_api_01",
            "event_type": "transaction_initiated",
            "event_timestamp": "2026-12-05T14:00:00Z",
            "channel": "web",
            "device_id": "dev_api_01",
            "ip_address": "198.51.100.55",
            "attributes": {
                "amount": 5200.0,
                "currency": "USD",
                "beneficiary_id": "ben_api_new",
                "account_balance": 5500.0,
            },
        },
        "context": {
            "baseline_avg_amount": 200.0,
            "known_beneficiaries": ["ben_api_old"],
        },
    }
    resp = client.post("/api/v1/agents/transaction/analyze", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["event_id"] == "evt_api_tx_01"
    assert body["signal_count"] == 3
    assert body["triggered_rules"] == [
        "transaction_unusual_amount",
        "transaction_new_beneficiary",
        "transaction_high_risk_combination",
    ]
    for sig_dict in body["signals"]:
        SignalContract.model_validate(sig_dict)
        validate_against_contract_schema("signal", sig_dict)

    # Reject extra fields on frozen EventContract
    bad_payload = {
        "event": {**payload["event"], "is_fraud": True},
    }
    bad_resp = client.post("/api/v1/agents/transaction/analyze", json=bad_payload)
    assert bad_resp.status_code == 422
    assert bad_resp.json()["error_code"] == "validation_error"
