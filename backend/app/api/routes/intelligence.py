"""Phase 2 Developer 1 routes for agents, memory, correlation, verification, and risk."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.memory import resolve_memory_adapter
from app.repositories.intelligence import IntelligenceRepositoryRegistry
from app.schemas.contracts import AgentId, SignalSeverity
from app.schemas.intelligence import (
    AgentAnalyzeRequest,
    AgentAnalyzeResponse,
    AgentListResponse,
    AgentStatusSummary,
    ConfirmedPatternListResponse,
    ConfirmedPatternMemoryRecord,
    ConfirmedPatternQuery,
    CorrelationAnalyzeRequest,
    CorrelationAnalyzeResponse,
    IntelligenceSummaryResponse,
    RawSignalListResponse,
    RawSignalMemoryRecord,
    RawSignalQuery,
    RiskAssessment,
    RiskScoreRequest,
    VerificationDecisionResult,
    VerificationRequest,
)
from app.services.intelligence import (
    analyze_device_events,
    analyze_login_events,
    build_intelligence_summary,
    get_agent_summaries,
    resolve_signals_from_request,
    run_correlation_analysis,
    run_risk_scoring_workflow,
    run_verification_workflow,
)

router = APIRouter(tags=["v1-intelligence"])


@router.get(
    "/agents",
    response_model=AgentListResponse,
    summary="List SentinelX domain agents and execution status",
)
def list_agents(db: Session = Depends(get_db)) -> AgentListResponse:
    return AgentListResponse(agents=get_agent_summaries(db))


@router.get(
    "/agents/login",
    response_model=AgentStatusSummary,
    summary="Get Login Agent status and rules",
)
def get_login_agent_status(db: Session = Depends(get_db)) -> AgentStatusSummary:
    summaries = get_agent_summaries(db)
    return next(item for item in summaries if str(item.agent_id) == str(AgentId.LOGIN_AGENT))


@router.get(
    "/agents/device",
    response_model=AgentStatusSummary,
    summary="Get Device Agent status and rules",
)
def get_device_agent_status(db: Session = Depends(get_db)) -> AgentStatusSummary:
    summaries = get_agent_summaries(db)
    return next(item for item in summaries if str(item.agent_id) == str(AgentId.DEVICE_AGENT))


@router.post(
    "/agents/login/analyze",
    response_model=AgentAnalyzeResponse,
    summary="Analyze canonical events with Login Agent",
)
def post_login_analyze(
    request: AgentAnalyzeRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AgentAnalyzeResponse:
    return analyze_login_events(session=db, settings=settings, request=request)


@router.post(
    "/agents/device/analyze",
    response_model=AgentAnalyzeResponse,
    summary="Analyze canonical events with Device Agent",
)
def post_device_analyze(
    request: AgentAnalyzeRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AgentAnalyzeResponse:
    return analyze_device_events(session=db, settings=settings, request=request)


@router.post(
    "/correlation/analyze",
    response_model=CorrelationAnalyzeResponse,
    summary="Correlate signals across account, device, IP, and confirmed patterns",
)
def post_correlation_analyze(
    request: CorrelationAnalyzeRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CorrelationAnalyzeResponse:
    resolved_signals, missing_ids = resolve_signals_from_request(
        session=db,
        signals=request.signals,
        signal_ids=request.signal_ids,
        default_to_all=True,
    )
    if missing_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Signal ID(s) not found: {', '.join(missing_ids)}",
        )
    return run_correlation_analysis(
        session=db,
        settings=settings,
        request=request,
        resolved_signals=resolved_signals,
    )


@router.post(
    "/verification/verify",
    response_model=VerificationDecisionResult,
    summary="Verify a correlated candidate and optionally promote to Confirmed Patterns",
)
def post_verification_verify(
    request: VerificationRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VerificationDecisionResult:
    candidate = request.candidate
    if candidate is None:
        if not request.correlation_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Provide either `candidate` or `correlation_id` to verify.",
            )
        candidate = IntelligenceRepositoryRegistry(db).correlations.get_by_id(
            request.correlation_id
        )
        if candidate is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Correlation candidate '{request.correlation_id}' not found.",
            )
    return run_verification_workflow(
        session=db,
        settings=settings,
        request=request,
        candidate=candidate,
    )


@router.post(
    "/risk/score",
    response_model=RiskAssessment,
    summary="Calculate deterministic risk score (0-100), band, and reason codes",
)
def post_risk_score(
    request: RiskScoreRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RiskAssessment:
    if request.signals is None and request.signal_ids is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Provide either `signals` or `signal_ids` for risk scoring.",
        )

    resolved_signals, missing_ids = resolve_signals_from_request(
        session=db,
        signals=request.signals,
        signal_ids=request.signal_ids,
        default_to_all=False,
    )
    if missing_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Signal ID(s) not found: {', '.join(missing_ids)}",
        )

    correlation = request.correlation
    if correlation is None and request.correlation_id:
        correlation = IntelligenceRepositoryRegistry(db).correlations.get_by_id(
            request.correlation_id
        )
        if correlation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Correlation candidate '{request.correlation_id}' not found.",
            )

    return run_risk_scoring_workflow(
        session=db,
        settings=settings,
        request=request,
        resolved_signals=resolved_signals,
        correlation=correlation,
    )


@router.get(
    "/memory/raw-signals",
    response_model=RawSignalListResponse,
    summary="Search provisional raw signals in SentinelX-Raw-Signals",
)
def get_raw_signals_memory(
    account_id: str | None = Query(default=None),
    agent_id: AgentId | None = Query(default=None),
    signal_type: str | None = Query(default=None),
    severity: SignalSeverity | None = Query(default=None),
    device_id: str | None = Query(default=None),
    ip_address: str | None = Query(default=None),
    q: str | None = Query(default=None, description="Substring search across evidence & IDs"),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RawSignalListResponse:
    adapter = resolve_memory_adapter(settings=settings, session=db)
    items = adapter.search_raw_signals(
        RawSignalQuery(
            account_id=account_id,
            agent_id=agent_id,
            signal_type=signal_type,
            severity=severity,
            device_id=device_id,
            ip_address=ip_address,
            query_text=q,
            limit=limit,
        )
    )
    provider = adapter.health_check().provider
    return RawSignalListResponse(items=items, total=len(items), provider=provider)


@router.post(
    "/memory/raw-signals",
    response_model=RawSignalMemoryRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Write a provisional observation to SentinelX-Raw-Signals",
)
def post_raw_signal_memory(
    record: RawSignalMemoryRecord,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RawSignalMemoryRecord:
    adapter = resolve_memory_adapter(settings=settings, session=db)
    return adapter.write_raw_signal(record)


@router.get(
    "/memory/confirmed-patterns",
    response_model=ConfirmedPatternListResponse,
    summary="Search verified patterns in SentinelX-Confirmed-Patterns",
)
def get_confirmed_patterns_memory(
    account_id: str | None = Query(default=None),
    device_id: str | None = Query(default=None),
    ip_address: str | None = Query(default=None),
    pattern_type: str | None = Query(default=None),
    q: str | None = Query(default=None, description="Substring search across patterns"),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ConfirmedPatternListResponse:
    adapter = resolve_memory_adapter(settings=settings, session=db)
    items = adapter.search_confirmed_patterns(
        ConfirmedPatternQuery(
            account_id=account_id,
            device_id=device_id,
            ip_address=ip_address,
            pattern_type=pattern_type,
            query_text=q,
            limit=limit,
        )
    )
    provider = adapter.health_check().provider
    return ConfirmedPatternListResponse(items=items, total=len(items), provider=provider)


@router.post(
    "/memory/confirmed-patterns",
    response_model=ConfirmedPatternMemoryRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Write a verified confirmed pattern with provenance to SentinelX-Confirmed-Patterns",
)
def post_confirmed_pattern_memory(
    record: ConfirmedPatternMemoryRecord,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ConfirmedPatternMemoryRecord:
    if not record.provenance.reason_codes or not record.source_signal_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Confirmed patterns require verified provenance and source_signal_ids.",
        )
    adapter = resolve_memory_adapter(settings=settings, session=db)
    return adapter.write_confirmed_pattern(record)


@router.get(
    "/intelligence/summary",
    response_model=IntelligenceSummaryResponse,
    summary="Aggregate Developer 1 Command Centre intelligence snapshot",
)
def get_intelligence_summary(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IntelligenceSummaryResponse:
    return build_intelligence_summary(session=db, settings=settings)
