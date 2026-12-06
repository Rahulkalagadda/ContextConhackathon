"""Developer 2 domain agent API routes under /api/v1/agents."""

from __future__ import annotations

from fastapi import APIRouter

from app.agents.support_agent import SupportAgent, SupportContext
from app.agents.transaction_agent import TransactionAgent, TransactionContext
from app.schemas.support import SupportAnalyzeRequest, SupportAnalyzeResponse
from app.schemas.transaction import TransactionAnalyzeRequest, TransactionAnalyzeResponse

router = APIRouter(prefix="/agents", tags=["v1-agents"])


@router.post(
    "/transaction/analyze",
    response_model=TransactionAnalyzeResponse,
    summary="Analyze one canonical Event with the deterministic Transaction Agent",
)
def analyze_transaction_event(
    payload: TransactionAnalyzeRequest,
) -> TransactionAnalyzeResponse:
    agent = TransactionAgent()
    ctx = (
        TransactionContext(
            baseline_avg_amount=payload.context.baseline_avg_amount,
            known_beneficiaries=payload.context.known_beneficiaries,
            recent_transactions=payload.context.recent_transactions,
            recent_events=payload.context.recent_events,
            prior_suspicious_signals=payload.context.prior_suspicious_signals,
        )
        if payload.context is not None
        else None
    )
    signals = agent.analyze(payload.event, context=ctx)
    return TransactionAnalyzeResponse(
        event_id=payload.event.event_id,
        signals=signals,
        signal_count=len(signals),
        triggered_rules=[sig.signal_type for sig in signals],
    )


@router.post(
    "/support/analyze",
    response_model=SupportAnalyzeResponse,
    summary="Analyze one canonical Event with the deterministic Support Agent",
)
def analyze_support_event(
    payload: SupportAnalyzeRequest,
) -> SupportAnalyzeResponse:
    agent = SupportAgent()
    ctx = (
        SupportContext(
            recent_support_events=payload.context.recent_support_events,
            recent_mfa_events=payload.context.recent_mfa_events,
            established_support_channels=payload.context.established_support_channels,
            known_device_ids=payload.context.known_device_ids,
            known_ip_addresses=payload.context.known_ip_addresses,
            recent_mfa_count=payload.context.recent_mfa_count,
        )
        if payload.context is not None
        else None
    )
    signals = agent.analyze(payload.event, context=ctx)
    return SupportAnalyzeResponse(
        event_id=payload.event.event_id,
        signals=signals,
        signal_count=len(signals),
        triggered_rules=[sig.signal_type for sig in signals],
    )
