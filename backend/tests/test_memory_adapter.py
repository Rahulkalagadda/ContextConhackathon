"""Unit tests for MemoryAdapter abstraction, MockMemoryAdapter, and MekoMemoryAdapter."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.memory import (
    MekoConfigurationError,
    MekoMemoryAdapter,
    MockMemoryAdapter,
    resolve_memory_adapter,
)
from app.schemas.contracts import RelatedEntity, SignalEvidence
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    ConfirmedPatternQuery,
    PatternProvenance,
    RawSignalMemoryRecord,
    RawSignalQuery,
    RelatedPatternIdentifiers,
)


def _sample_raw_record(
    memory_id: str = "mem_raw_test_1",
    signal_id: str = "sig_test_1",
    account_id: str = "acct_test_1",
) -> RawSignalMemoryRecord:
    return RawSignalMemoryRecord(
        memory_id=memory_id,
        signal_id=signal_id,
        account_id=account_id,
        agent_id="login_agent",
        signal_type="multiple_failed_login_attempts",
        severity="high",
        confidence=0.82,
        evidence=[
            SignalEvidence(
                key="failed_attempts",
                value=4,
                description="4 failed login attempts observed in 10 minutes.",
            )
        ],
        related_entities=[
            RelatedEntity(
                entity_type="ip_address",
                entity_id="198.51.100.77",
                relationship="source_ip",
            )
        ],
        observed_at="2026-12-05T09:00:00Z",
        source_event_ids=["evt_test_1", "evt_test_2"],
    )


def _sample_pattern_record(
    pattern_id: str = "pat_test_1",
    source_signal_ids: list[str] | None = None,
) -> ConfirmedPatternMemoryRecord:
    sigs = source_signal_ids or ["sig_test_1", "sig_test_2"]
    return ConfirmedPatternMemoryRecord(
        pattern_id=pattern_id,
        pattern_type="login_plus_device_ato",
        description="Verified login anomaly followed by unfamiliar device reuse.",
        related_identifiers=RelatedPatternIdentifiers(
            account_ids=["acct_test_1"],
            device_ids=["dev_test_99"],
            ip_addresses=["198.51.100.77"],
        ),
        source_signal_ids=sigs,
        source_event_ids=["evt_test_1", "evt_test_2"],
        verification_method="deterministic_multi_agent_corroboration",
        provenance=PatternProvenance(
            correlation_id="corr_test_1",
            verified_by="sentinelx_verification_service",
            rule_version="sentinelx-verify-v2.0",
            reason_codes=["MULTI_AGENT_CORROBORATED"],
            evidence_summary=["Cross-agent login + device anomaly verified."],
            verified_at="2026-12-05T09:05:00Z",
        ),
        confidence=0.87,
        created_at="2026-12-05T09:05:00Z",
    )


def test_mock_memory_adapter_separates_datapacks_and_deduplicates(
    db_session: Session,
) -> None:
    adapter = MockMemoryAdapter(session=db_session)
    raw = _sample_raw_record()
    written_raw = adapter.write_raw_signal(raw)
    assert written_raw.status == "provisional"
    assert written_raw.datapack == "SentinelX-Raw-Signals"

    # Writing raw signal must NOT create any confirmed pattern.
    assert adapter.search_confirmed_patterns(ConfirmedPatternQuery()) == []

    # Writing duplicate raw signal_id returns existing without creating a second row.
    duplicate_raw = _sample_raw_record(memory_id="mem_raw_dup", signal_id="sig_test_1")
    deduped = adapter.write_raw_signal(duplicate_raw)
    assert deduped.memory_id == "mem_raw_test_1"
    assert len(adapter.search_raw_signals(RawSignalQuery())) == 1

    # Write confirmed pattern explicitly.
    pat = _sample_pattern_record()
    written_pat = adapter.write_confirmed_pattern(pat)
    assert written_pat.status == "verified"
    assert written_pat.datapack == "SentinelX-Confirmed-Patterns"

    # Duplicate pattern for identical source_signal_ids is deduplicated.
    dup_pat = _sample_pattern_record(pattern_id="pat_test_dup")
    deduped_pat = adapter.write_confirmed_pattern(dup_pat)
    assert deduped_pat.pattern_id == "pat_test_1"
    assert len(adapter.search_confirmed_patterns(ConfirmedPatternQuery())) == 1

    # Search filtering works across device and IP entities.
    by_ip = adapter.search_raw_signals(RawSignalQuery(ip_address="198.51.100.77"))
    assert len(by_ip) == 1
    assert adapter.search_confirmed_patterns(ConfirmedPatternQuery(device_id="dev_test_99"))


def test_raw_memory_rejects_sensitive_evidence_keys() -> None:
    with pytest.raises(ValidationError):
        RawSignalMemoryRecord(
            memory_id="mem_bad_secret",
            signal_id="sig_bad",
            account_id="acct_1",
            agent_id="login_agent",
            signal_type="login_attempt",
            severity="low",
            confidence=0.5,
            evidence=[
                SignalEvidence(
                    key="raw_password",
                    value="should_never_persist",
                    description="Invalid sensitive field",
                )
            ],
            related_entities=[],
            observed_at="2026-12-05T09:00:00Z",
            source_event_ids=["evt_1"],
        )


def test_meko_adapter_isolated_and_defaults_to_mock_when_unconfigured() -> None:
    settings_default = Settings(
        memory_provider="meko",
        memory_fallback_to_mock=True,
        meko_enabled=False,
        meko_base_url="",
        meko_api_key="",
    )
    adapter = resolve_memory_adapter(settings=settings_default)
    assert isinstance(adapter, MockMemoryAdapter)
    health = adapter.health_check()
    assert health.provider == "mock"
    assert health.requested_provider == "meko"
    assert health.fallback_active is True
    assert len(health.missing_requirements) >= 2

    meko_direct = MekoMemoryAdapter(settings_default)
    meko_health = meko_direct.health_check()
    assert meko_health.provider == "meko"
    assert meko_health.configured is False
    with pytest.raises(MekoConfigurationError):
        meko_direct.search_raw_signals(RawSignalQuery())
