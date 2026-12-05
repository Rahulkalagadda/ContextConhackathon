"""Service orchestration layer connecting agents, memory, correlation, verification, and risk."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.agents import DeviceAgent, DeviceAgentConfig, LoginAgent, LoginAgentConfig
from app.agents.common import signal_to_raw_memory_record
from app.core.config import Settings
from app.core.logging import get_logger
from app.memory import inspect_memory_provider_health, resolve_memory_adapter
from app.repositories.contracts import RepositoryRegistry
from app.repositories.intelligence import IntelligenceRepositoryRegistry
from app.schemas.contracts import AgentId, EventContract, SignalContract
from app.schemas.intelligence import (
    AgentAnalyzeRequest,
    AgentAnalyzeResponse,
    AgentStatusSummary,
    ConfirmedPatternQuery,
    CorrelationAnalyzeRequest,
    CorrelationAnalyzeResponse,
    CorrelationCandidate,
    IntelligenceSummaryResponse,
    RawSignalQuery,
    RiskAssessment,
    RiskScoreRequest,
    VerificationDecisionResult,
    VerificationRequest,
)
from app.services.correlation import CorrelationConfig, CorrelationEngine
from app.services.risk_scoring import RiskScoringEngine
from app.services.verification import VerificationService

logger = get_logger(__name__)


def _login_agent_from_settings(settings: Settings) -> LoginAgent:
    return LoginAgent(
        LoginAgentConfig(
            failed_login_threshold=settings.login_failed_threshold,
            failed_window_minutes=settings.login_failed_window_minutes,
            geo_window_minutes=settings.login_geo_window_minutes,
        )
    )


def _device_agent_from_settings(settings: Settings) -> DeviceAgent:
    return DeviceAgent(
        DeviceAgentConfig(
            multi_account_threshold=settings.device_multi_account_threshold,
            rapid_device_change_threshold=settings.device_rapid_change_threshold,
            rapid_device_window_minutes=settings.device_rapid_change_window_minutes,
        )
    )


def get_agent_summaries(session: Session) -> list[AgentStatusSummary]:
    """Return status cards for Developer 1 operational agents and Developer 2 placeholders."""
    contract_repo = RepositoryRegistry(session)
    intel_repo = IntelligenceRepositoryRegistry(session)
    all_signals = contract_repo.signals.list_all()

    def _build_dev1_summary(
        agent_id: AgentId,
        name: str,
        rules: list[str],
        notes: str,
    ) -> AgentStatusSummary:
        exec_row = intel_repo.get_agent_execution(str(agent_id))
        agent_sigs = [sig for sig in all_signals if str(sig.agent_id) == str(agent_id)]
        agent_sigs.sort(key=lambda item: (item.observed_at, item.signal_id))

        latest_sig = (
            SignalContract.model_validate(exec_row.latest_signal_json)
            if exec_row and exec_row.latest_signal_json
            else (agent_sigs[-1] if agent_sigs else None)
        )
        events_analyzed = exec_row.events_analyzed if exec_row else len(agent_sigs)
        signals_count = (
            max(exec_row.signals_generated_count, len(agent_sigs))
            if exec_row
            else len(agent_sigs)
        )
        last_exec = (
            datetime.fromisoformat(exec_row.last_executed_at.replace("Z", "+00:00"))
            if exec_row and exec_row.last_executed_at
            else (latest_sig.observed_at if latest_sig else None)
        )
        return AgentStatusSummary(
            agent_id=agent_id,
            name=name,
            owner="developer_1",
            operational=True,
            status="active",
            events_analyzed=events_analyzed,
            signals_generated_count=signals_count,
            latest_signal=latest_sig,
            last_executed_at=last_exec,
            configured_rules=rules,
            notes=notes,
        )

    def _build_dev2_placeholder(
        agent_id: AgentId,
        name: str,
        notes: str,
    ) -> AgentStatusSummary:
        agent_sigs = [sig for sig in all_signals if str(sig.agent_id) == str(agent_id)]
        latest_sig = agent_sigs[-1] if agent_sigs else None
        return AgentStatusSummary(
            agent_id=agent_id,
            name=name,
            owner="developer_2",
            operational=False,
            status="placeholder_dev2",
            events_analyzed=0,
            signals_generated_count=len(agent_sigs),
            latest_signal=latest_sig,
            last_executed_at=None,
            configured_rules=[],
            notes=notes,
        )

    return [
        _build_dev1_summary(
            agent_id=AgentId.LOGIN_AGENT,
            name="Login Agent",
            rules=[
                "multiple_failed_login_attempts",
                "login_success_after_failures",
                "login_unfamiliar_ip",
                "login_unfamiliar_device",
                "login_geo_inconsistency",
                "login_unusual_hour",
            ],
            notes="Operational deterministic authentication anomaly agent (Developer 1).",
        ),
        _build_dev1_summary(
            agent_id=AgentId.DEVICE_AGENT,
            name="Device Agent",
            rules=[
                "device_first_seen",
                "device_fingerprint_mismatch",
                "device_multi_account_reuse",
                "device_suspicious_reuse",
                "rapid_device_switching",
                "device_confirmed_pattern_match",
            ],
            notes="Operational deterministic device integrity & reuse agent (Developer 1).",
        ),
        _build_dev2_placeholder(
            agent_id=AgentId.TRANSACTION_AGENT,
            name="Transaction Agent",
            notes=(
                "Developer 2 integration placeholder. Displays static fixture data only; "
                "live transaction scoring belongs to Developer 2."
            ),
        ),
        _build_dev2_placeholder(
            agent_id=AgentId.SUPPORT_AGENT,
            name="Support Agent",
            notes=(
                "Developer 2 integration placeholder. Displays static fixture data only; "
                "live support-channel analysis belongs to Developer 2."
            ),
        ),
    ]


def analyze_login_events(
    session: Session,
    settings: Settings,
    request: AgentAnalyzeRequest,
) -> AgentAnalyzeResponse:
    """Run Login Agent against incoming events, optionally persisting signals & raw memory."""
    contract_repo = RepositoryRegistry(session)
    intel_repo = IntelligenceRepositoryRegistry(session)
    adapter = resolve_memory_adapter(settings=settings, session=session)

    stored_events = contract_repo.events.list_all()
    stored_signals = contract_repo.signals.list_all()
    combined_history = list(
        {e.event_id: e for e in (*stored_events, *request.history_events)}.values()
    )

    agent = _login_agent_from_settings(settings)
    generated = agent.analyze_batch(
        request.events,
        history=combined_history,
        existing_signals=stored_signals if request.persist else (),
    )

    executed_at = datetime.now(UTC)
    raw_written = 0

    if request.persist:
        contract_repo.events.upsert_many(request.events)
        if generated:
            contract_repo.signals.upsert_many(generated)
        if request.write_to_raw_memory:
            for sig in generated:
                raw_rec = signal_to_raw_memory_record(sig)
                adapter.write_raw_signal(raw_rec)
                raw_written += 1
        intel_repo.record_agent_execution(
            agent_id=str(AgentId.LOGIN_AGENT),
            events_analyzed=len(request.events),
            generated_signals=generated,
            executed_at=executed_at,
        )

    logger.info(
        "Login Agent analysis completed",
        extra={
            "events_analyzed": len(request.events),
            "signals_generated": len(generated),
            "persisted": request.persist,
        },
    )
    return AgentAnalyzeResponse(
        agent_id=AgentId.LOGIN_AGENT,
        events_analyzed=len(request.events),
        signals_generated=generated,
        raw_memory_records_written=raw_written,
        executed_at=executed_at,
    )


def analyze_device_events(
    session: Session,
    settings: Settings,
    request: AgentAnalyzeRequest,
) -> AgentAnalyzeResponse:
    """Run Device Agent against incoming events, confirmed patterns, and global device history."""
    contract_repo = RepositoryRegistry(session)
    intel_repo = IntelligenceRepositoryRegistry(session)
    adapter = resolve_memory_adapter(settings=settings, session=session)

    stored_events = contract_repo.events.list_all()
    stored_signals = contract_repo.signals.list_all()
    confirmed_patterns = adapter.search_confirmed_patterns(ConfirmedPatternQuery(limit=500))
    combined_global = list(
        {e.event_id: e for e in (*stored_events, *request.history_events)}.values()
    )
    suspicious_prior = [
        sig for sig in stored_signals if str(sig.severity) in {"high", "critical"}
    ]

    agent = _device_agent_from_settings(settings)
    generated = agent.analyze_batch(
        request.events,
        account_history=combined_global,
        global_history=combined_global,
        confirmed_patterns=confirmed_patterns,
        prior_suspicious_signals=suspicious_prior,
        existing_signals=stored_signals if request.persist else (),
    )

    executed_at = datetime.now(UTC)
    raw_written = 0

    if request.persist:
        contract_repo.events.upsert_many(request.events)
        if generated:
            contract_repo.signals.upsert_many(generated)
        if request.write_to_raw_memory:
            for sig in generated:
                raw_rec = signal_to_raw_memory_record(sig)
                adapter.write_raw_signal(raw_rec)
                raw_written += 1
        intel_repo.record_agent_execution(
            agent_id=str(AgentId.DEVICE_AGENT),
            events_analyzed=len(request.events),
            generated_signals=generated,
            executed_at=executed_at,
        )

    logger.info(
        "Device Agent analysis completed",
        extra={
            "events_analyzed": len(request.events),
            "signals_generated": len(generated),
            "persisted": request.persist,
        },
    )
    return AgentAnalyzeResponse(
        agent_id=AgentId.DEVICE_AGENT,
        events_analyzed=len(request.events),
        signals_generated=generated,
        raw_memory_records_written=raw_written,
        executed_at=executed_at,
    )


def resolve_signals_from_request(
    session: Session,
    signals: list[SignalContract] | None,
    signal_ids: list[str] | None,
    default_to_all: bool = False,
) -> tuple[list[SignalContract], list[str]]:
    """Resolve signals either from inline payload or persisted SQLite signal IDs."""
    if signals is not None:
        return signals, []
    contract_repo = RepositoryRegistry(session)
    if signal_ids is not None:
        resolved: list[SignalContract] = []
        missing: list[str] = []
        for sid in signal_ids:
            found = contract_repo.signals.get_by_id(sid)
            if found is None:
                missing.append(sid)
            else:
                resolved.append(found)
        return resolved, missing
    if default_to_all:
        return contract_repo.signals.list_all(), []
    return [], []


def run_correlation_analysis(
    session: Session,
    settings: Settings,
    request: CorrelationAnalyzeRequest,
    resolved_signals: list[SignalContract],
) -> CorrelationAnalyzeResponse:
    """Correlate signals with memory context and persist unique candidates."""
    adapter = resolve_memory_adapter(settings=settings, session=session)
    intel_repo = IntelligenceRepositoryRegistry(session)

    confirmed_patterns = adapter.search_confirmed_patterns(ConfirmedPatternQuery(limit=500))
    raw_signals = adapter.search_raw_signals(RawSignalQuery(limit=500))

    engine = CorrelationEngine(
        CorrelationConfig(window_minutes=settings.correlation_window_minutes)
    )
    result = engine.correlate(
        resolved_signals,
        confirmed_patterns=confirmed_patterns,
        raw_signals=raw_signals,
        window_minutes_override=request.window_minutes,
    )

    persisted = 0
    if request.persist and result.candidates:
        persisted = intel_repo.correlations.upsert_many(result.candidates)

    return CorrelationAnalyzeResponse(result=result, persisted_candidates=persisted)


def run_verification_workflow(
    session: Session,
    settings: Settings,
    request: VerificationRequest,
    candidate: CorrelationCandidate,
) -> VerificationDecisionResult:
    """Verify a correlated candidate and persist decision + optional confirmed pattern."""
    contract_repo = RepositoryRegistry(session)
    intel_repo = IntelligenceRepositoryRegistry(session)
    adapter = resolve_memory_adapter(settings=settings, session=session)

    all_signals_map = {sig.signal_id: sig for sig in contract_repo.signals.list_all()}
    for sig in request.signals:
        all_signals_map[sig.signal_id] = sig

    raw_history = adapter.search_raw_signals(RawSignalQuery(limit=500))
    existing_patterns = adapter.search_confirmed_patterns(ConfirmedPatternQuery(limit=500))

    svc = VerificationService()
    decision = svc.verify(
        candidate=candidate,
        signals=list(all_signals_map.values()),
        historical_evidence=raw_history,
        existing_patterns=existing_patterns,
        memory_adapter=adapter if request.persist else None,
    )

    if request.persist:
        intel_repo.verifications.upsert_many([decision])

    return decision


def run_risk_scoring_workflow(
    session: Session,
    settings: Settings,
    request: RiskScoreRequest,
    resolved_signals: list[SignalContract],
    correlation: CorrelationCandidate | None,
) -> RiskAssessment:
    """Compute deterministic risk score and optionally persist the assessment."""
    adapter = resolve_memory_adapter(settings=settings, session=session)
    intel_repo = IntelligenceRepositoryRegistry(session)
    all_patterns = adapter.search_confirmed_patterns(ConfirmedPatternQuery(limit=500))

    if request.matched_pattern_ids is not None:
        id_set = set(request.matched_pattern_ids)
        patterns = [pat for pat in all_patterns if pat.pattern_id in id_set]
    else:
        patterns = all_patterns

    assessment = RiskScoringEngine().score(
        signals=resolved_signals,
        confirmed_patterns=patterns,
        correlation=correlation,
    )

    if request.persist:
        intel_repo.risk_assessments.upsert_many([assessment])

    return assessment


def build_intelligence_summary(
    session: Session,
    settings: Settings,
) -> IntelligenceSummaryResponse:
    """Aggregate Developer 1 Command Centre telemetry from SQLite and memory adapter."""
    contract_repo = RepositoryRegistry(session)
    intel_repo = IntelligenceRepositoryRegistry(session)
    adapter = resolve_memory_adapter(settings=settings, session=session)

    events: list[EventContract] = contract_repo.events.list_all()
    signals: list[SignalContract] = contract_repo.signals.list_all()
    investigations = contract_repo.investigations.list_all()
    correlations = intel_repo.correlations.list_all()
    verifications = intel_repo.verifications.list_all()
    assessments = intel_repo.risk_assessments.list_all()
    confirmed_patterns = adapter.search_confirmed_patterns(ConfirmedPatternQuery(limit=500))

    active_inv_count = sum(
        1
        for inv in investigations
        if str(inv.status) in {"open", "monitoring", "escalated"}
    )

    risk_distribution = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    for assessment in assessments:
        band = str(assessment.risk_band)
        if band in risk_distribution:
            risk_distribution[band] += 1

    recent_events = sorted(
        events, key=lambda item: (item.event_timestamp, item.event_id), reverse=True
    )[:10]
    high_risk_alerts = sorted(
        [sig for sig in signals if str(sig.severity) in {"high", "critical"}],
        key=lambda item: (item.observed_at, item.signal_id),
        reverse=True,
    )[:10]

    latest_correlations = sorted(
        correlations, key=lambda item: (item.window_end, item.correlation_id), reverse=True
    )[:10]
    latest_verifications = sorted(
        verifications,
        key=lambda item: (item.provenance.evaluated_at, item.decision_id),
        reverse=True,
    )[:10]
    latest_assessments = sorted(
        assessments,
        key=lambda item: (item.assessed_at, item.assessment_id),
        reverse=True,
    )[:10]

    return IntelligenceSummaryResponse(
        events_processed=len(events),
        generated_signals=len(signals),
        active_investigations=active_inv_count,
        correlated_candidates=len(correlations),
        verified_patterns=len(confirmed_patterns),
        risk_assessments_count=len(assessments),
        risk_distribution=risk_distribution,
        recent_events=recent_events,
        high_risk_alerts=high_risk_alerts,
        latest_correlations=latest_correlations,
        latest_verifications=latest_verifications,
        latest_risk_assessments=latest_assessments,
        agent_statuses=get_agent_summaries(session),
        memory_provider=inspect_memory_provider_health(settings=settings, session=session),
        simulated_data_notice=(
            "Developer 1 Intelligence Pipeline running on synthetic/simulated event telemetry "
            "and local collective memory. Transaction and Support are Developer 2 placeholders."
        ),
        generated_at=datetime.now(UTC),
    )
