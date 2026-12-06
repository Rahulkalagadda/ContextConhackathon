"""SQLite persistence tests for Investigation and Decision Audit repositories."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import inspect

from app.core.config import REPO_ROOT
from app.core.database import build_engine, get_session_factory, init_db
from app.models.entities import AuditModel, InvestigationModel
from app.repositories import (
    AuditRepository,
    DuplicateEntityError,
    InvestigationRepository,
)
from app.schemas.contracts import AuditContract, InvestigationContract
from app.schemas.schema_validator import validate_against_contract_schema


def _make_session(db_path: Path):
    engine = build_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    session_factory = get_session_factory(engine)
    return engine, session_factory


def test_investigation_sqlite_roundtrip_order_and_pk_constraint(tmp_path: Path) -> None:
    db_path = tmp_path / "inv_test.db"
    engine, session_factory = _make_session(db_path)
    try:
        assert "investigations" in inspect(engine).get_table_names()

        inv = InvestigationContract.model_validate(
            {
                "investigation_id": "inv_db_001",
                "account_id": "acct_db_001",
                "risk_score": 88.25,
                "risk_band": "critical",
                "status": "escalated",
                "timeline": [
                    {
                        "timestamp": "2026-12-05T11:05:00Z",
                        "actor": "support_agent",
                        "event_summary": "First supplied entry (kept first).",
                        "ref_id": "sig_2",
                    },
                    {
                        "timestamp": "2026-12-05T11:01:00Z",
                        "actor": "transaction_agent",
                        "event_summary": "Second supplied entry (kept second).",
                        "ref_id": None,
                    },
                ],
                "recommendation": "temporary_lock",
            }
        )

        with session_factory() as session:
            repo = InvestigationRepository(session)
            created = repo.create(inv)
            assert created.model_dump(mode="json") == inv.model_dump(mode="json")
            assert repo.count() == 1

            # Primary key uniqueness enforced on create
            with pytest.raises(DuplicateEntityError):
                repo.create(inv)

        # Fresh session round trip + ORM internal metadata verification
        with session_factory() as session:
            repo = InvestigationRepository(session)
            fetched = repo.get_by_id("inv_db_001")
            assert fetched is not None
            dumped = fetched.model_dump(mode="json")
            validate_against_contract_schema("investigation", dumped)
            assert "persisted_at" not in dumped
            assert "updated_at" not in dumped
            assert [e["actor"] for e in dumped["timeline"]] == [
                "support_agent",
                "transaction_agent",
            ]

            orm_row = session.get(InvestigationModel, "inv_db_001")
            assert orm_row is not None
            assert orm_row.persisted_at.endswith("Z")
            assert len(orm_row.timeline_json) == 2

            # Upsert updates status cleanly
            updated_inv = inv.model_copy(update={"status": "resolved"})
            saved = repo.upsert(updated_inv)
            assert saved.status == "resolved"
            assert repo.count() == 1
    finally:
        engine.dispose()


def test_audit_sqlite_roundtrip_nested_json_and_pk_constraint(tmp_path: Path) -> None:
    db_path = tmp_path / "audit_test.db"
    engine, session_factory = _make_session(db_path)
    try:
        assert "audits" in inspect(engine).get_table_names()

        audit = AuditContract.model_validate(
            {
                "trace_id": "trace_db_001",
                "event_ids": ["evt_10", "evt_11"],
                "signal_ids": ["sig_10", "sig_11"],
                "memory_refs": [
                    {
                        "namespace": "SentinelX-Confirmed-Patterns",
                        "memory_id": "pat_db_01",
                        "summary": "Confirmed cross-account SIM swap chain.",
                    }
                ],
                "score_components": {"support_bypass": 30.0, "tx_amount": 35.0},
                "rule_version": "dev2-mock-v1.0",
                "recommendation": "escalate_review",
                "created_at": "2026-12-05T12:00:00Z",
            }
        )

        with session_factory() as session:
            repo = AuditRepository(session)
            created = repo.create(audit)
            assert created.model_dump(mode="json") == audit.model_dump(mode="json")
            assert repo.count() == 1

            with pytest.raises(DuplicateEntityError):
                repo.create(audit)

        with session_factory() as session:
            repo = AuditRepository(session)
            fetched = repo.get_by_id("trace_db_001")
            assert fetched is not None
            dumped = fetched.model_dump(mode="json")
            validate_against_contract_schema("audit", dumped)
            assert "persisted_at" not in dumped
            assert dumped["memory_refs"][0]["namespace"] == "SentinelX-Confirmed-Patterns"
            assert dumped["score_components"] == {"support_bypass": 30.0, "tx_amount": 35.0}

            orm_row = session.get(AuditModel, "trace_db_001")
            assert orm_row is not None
            assert orm_row.persisted_at.endswith("Z")
            assert len(orm_row.memory_refs_json) == 1
    finally:
        engine.dispose()


def test_multiple_records_filtering_and_dev1_db_isolation(tmp_path: Path) -> None:
    dev1_db = REPO_ROOT / "backend" / "sentinelx_dev1.db"
    dev1_mtime_before = dev1_db.stat().st_mtime if dev1_db.exists() else None

    db_path = tmp_path / "multi_dev2.db"
    engine, session_factory = _make_session(db_path)
    try:
        with session_factory() as session:
            inv_repo = InvestigationRepository(session)
            audit_repo = AuditRepository(session)

            for idx, (acct, band, status) in enumerate(
                [
                    ("acct_a", "low", "monitoring"),
                    ("acct_a", "high", "open"),
                    ("acct_b", "critical", "escalated"),
                ],
                start=1,
            ):
                inv_repo.create(
                    InvestigationContract.model_validate(
                        {
                            "investigation_id": f"inv_m_{idx}",
                            "account_id": acct,
                            "risk_score": 20.0 * idx,
                            "risk_band": band,
                            "status": status,
                            "timeline": [
                                {
                                    "timestamp": f"2026-12-05T10:0{idx}:00Z",
                                    "actor": "transaction_agent",
                                    "event_summary": f"Summary {idx}",
                                }
                            ],
                            "recommendation": "monitor",
                        }
                    )
                )

            for idx, rv in enumerate(["v1.0", "v2.0", "v2.0"], start=1):
                audit_repo.create(
                    AuditContract.model_validate(
                        {
                            "trace_id": f"trace_m_{idx}",
                            "event_ids": [f"evt_{idx}"],
                            "signal_ids": [f"sig_{idx}"],
                            "memory_refs": [],
                            "score_components": {"base": float(idx * 10)},
                            "rule_version": rv,
                            "recommendation": "monitor",
                            "created_at": f"2026-12-05T10:1{idx}:00Z",
                        }
                    )
                )

            assert inv_repo.count() == 3
            assert len(inv_repo.list_all(account_id="acct_a")) == 2
            assert len(inv_repo.list_all(risk_band="critical")) == 1
            assert len(inv_repo.list_all(status="open")) == 1

            assert audit_repo.count() == 3
            assert len(audit_repo.list_all(rule_version="v2.0")) == 2
            assert inv_repo.get_by_id("missing") is None
            assert audit_repo.get_by_id("missing") is None
    finally:
        engine.dispose()

    dev1_mtime_after = dev1_db.stat().st_mtime if dev1_db.exists() else None
    assert dev1_mtime_before == dev1_mtime_after
