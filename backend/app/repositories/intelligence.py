"""Phase 2 persistence repositories for collective memory, correlation, verification, and risk."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.entities import (
    AgentExecutionModel,
    ConfirmedPatternMemoryModel,
    CorrelationCandidateModel,
    RawSignalMemoryModel,
    RiskAssessmentModel,
    VerificationDecisionModel,
)
from app.repositories.contracts import RepoSpec, SQLiteContractRepository
from app.schemas.contracts import SignalContract
from app.schemas.intelligence import (
    ConfirmedPatternMemoryRecord,
    CorrelationCandidate,
    RawSignalMemoryRecord,
    RiskAssessment,
    VerificationDecisionResult,
)

RAW_SIGNAL_MEMORY_SPEC: RepoSpec[RawSignalMemoryModel, RawSignalMemoryRecord] = RepoSpec(
    model_cls=RawSignalMemoryModel,
    schema_cls=RawSignalMemoryRecord,
    pk_attr="memory_id",
    order_attr="observed_at",
    account_filter_attr="account_id",
    to_model=lambda item, payload: RawSignalMemoryModel(
        memory_id=item.memory_id,
        signal_id=item.signal_id,
        account_id=item.account_id,
        agent_id=str(item.agent_id),
        signal_type=item.signal_type,
        severity=str(item.severity),
        observed_at=str(payload["observed_at"]),
        status=item.status,
        payload_json=payload,
    ),
)

CONFIRMED_PATTERN_MEMORY_SPEC: RepoSpec[
    ConfirmedPatternMemoryModel, ConfirmedPatternMemoryRecord
] = RepoSpec(
    model_cls=ConfirmedPatternMemoryModel,
    schema_cls=ConfirmedPatternMemoryRecord,
    pk_attr="pattern_id",
    order_attr="created_at",
    account_filter_attr=None,
    to_model=lambda item, payload: ConfirmedPatternMemoryModel(
        pattern_id=item.pattern_id,
        pattern_type=item.pattern_type,
        verification_result=item.verification_result,
        confidence=item.confidence,
        created_at=str(payload["created_at"]),
        status=item.status,
        payload_json=payload,
    ),
)

CORRELATION_CANDIDATE_SPEC: RepoSpec[
    CorrelationCandidateModel, CorrelationCandidate
] = RepoSpec(
    model_cls=CorrelationCandidateModel,
    schema_cls=CorrelationCandidate,
    pk_attr="correlation_id",
    order_attr="window_end",
    account_filter_attr="account_id",
    to_model=lambda item, payload: CorrelationCandidateModel(
        correlation_id=item.correlation_id,
        account_id=item.account_id,
        window_start=str(payload["window_start"]),
        window_end=str(payload["window_end"]),
        verification_status=item.verification_status,
        payload_json=payload,
    ),
)

VERIFICATION_DECISION_SPEC: RepoSpec[
    VerificationDecisionModel, VerificationDecisionResult
] = RepoSpec(
    model_cls=VerificationDecisionModel,
    schema_cls=VerificationDecisionResult,
    pk_attr="decision_id",
    order_attr="evaluated_at",
    account_filter_attr=None,
    to_model=lambda item, payload: VerificationDecisionModel(
        decision_id=item.decision_id,
        correlation_id=item.correlation_id,
        outcome=item.outcome,
        evaluated_at=str(payload["provenance"]["evaluated_at"]),
        payload_json=payload,
    ),
)

RISK_ASSESSMENT_SPEC: RepoSpec[RiskAssessmentModel, RiskAssessment] = RepoSpec(
    model_cls=RiskAssessmentModel,
    schema_cls=RiskAssessment,
    pk_attr="assessment_id",
    order_attr="assessed_at",
    account_filter_attr="account_id",
    to_model=lambda item, payload: RiskAssessmentModel(
        assessment_id=item.assessment_id,
        account_id=item.account_id,
        correlation_id=item.correlation_id,
        risk_score=item.risk_score,
        risk_band=str(item.risk_band),
        assessed_at=str(payload["assessed_at"]),
        payload_json=payload,
    ),
)


class IntelligenceRepositoryRegistry:
    """Typed accessors for Phase 2 intelligence persistence tables."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self.raw_memories = SQLiteContractRepository(session, RAW_SIGNAL_MEMORY_SPEC)
        self.confirmed_patterns = SQLiteContractRepository(
            session, CONFIRMED_PATTERN_MEMORY_SPEC
        )
        self.correlations = SQLiteContractRepository(session, CORRELATION_CANDIDATE_SPEC)
        self.verifications = SQLiteContractRepository(session, VERIFICATION_DECISION_SPEC)
        self.risk_assessments = SQLiteContractRepository(session, RISK_ASSESSMENT_SPEC)

    def record_agent_execution(
        self,
        agent_id: str,
        events_analyzed: int,
        generated_signals: list[SignalContract],
        executed_at: datetime,
    ) -> AgentExecutionModel:
        existing = self._session.get(AgentExecutionModel, agent_id)
        latest_signal_payload = (
            generated_signals[-1].model_dump(mode="json") if generated_signals else None
        )
        timestamp_str = executed_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        if existing is None:
            record = AgentExecutionModel(
                agent_id=agent_id,
                events_analyzed=events_analyzed,
                signals_generated_count=len(generated_signals),
                last_executed_at=timestamp_str,
                latest_signal_json=latest_signal_payload,
            )
            self._session.add(record)
            self._session.commit()
            return record

        existing.events_analyzed += events_analyzed
        existing.signals_generated_count += len(generated_signals)
        existing.last_executed_at = timestamp_str
        if latest_signal_payload is not None:
            existing.latest_signal_json = latest_signal_payload
        self._session.commit()
        return existing

    def get_agent_execution(self, agent_id: str) -> AgentExecutionModel | None:
        return self._session.get(AgentExecutionModel, agent_id)
