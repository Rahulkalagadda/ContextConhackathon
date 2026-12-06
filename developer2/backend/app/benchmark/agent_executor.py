"""Typed agent execution adapter wrapping Developer 2 agents and optional Dev 1 hooks."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from app.agents.support_agent import SupportAgent, SupportContext
from app.agents.transaction_agent import TransactionAgent, TransactionContext
from app.benchmark.memory.models import MemoryRecord
from app.schemas.contracts import AgentId, EventContract, EventType, SignalContract
from app.schemas.schema_validator import validate_contract_roundtrip


class MissingAgentCoverageError(Exception):
    """Raised when `require_all_agents=True` and Login/Device adapters are unavailable."""


class ExternalEventAgentAdapter(Protocol):
    """Optional injectable adapter interface for Developer 1 Login/Device agents."""

    @property
    def agent_id(self) -> AgentId: ...

    def analyze(
        self,
        event: EventContract,
        *,
        prior_events: Sequence[EventContract],
        shared_memory_records: Sequence[MemoryRecord],
    ) -> list[SignalContract]: ...


class AgentCoverageSummary(BaseModel):
    """Explicit report of which domain agents were available vs missing."""

    model_config = ConfigDict(extra="forbid")

    partial_coverage: bool
    available_agents: list[str]
    unavailable_agents: list[str]
    supported_event_types: list[str]
    unsupported_event_types: list[str]


@dataclass(frozen=True)
class AgentExecutionOutcome:
    """Result of executing an agent for one EventContract."""

    agent_id: AgentId | None
    execution_status: Literal[
        "executed",
        "unsupported_agent_missing",
        "agent_error",
    ]
    signals: list[SignalContract]
    error_message: str | None = None


class BenchmarkAgentExecutor:
    """Dispatches canonical events to unmodified Dev 2 agents and optional external adapters."""

    def __init__(
        self,
        *,
        transaction_agent: TransactionAgent | None = None,
        support_agent: SupportAgent | None = None,
        external_adapters: dict[EventType, ExternalEventAgentAdapter] | None = None,
    ) -> None:
        self._transaction_agent = transaction_agent or TransactionAgent()
        self._support_agent = support_agent or SupportAgent()
        self._external_adapters: dict[str, ExternalEventAgentAdapter] = {
            str(k): v for k, v in (external_adapters or {}).items()
        }

    def coverage_summary(self) -> AgentCoverageSummary:
        """Report exact agent availability without pretending partial coverage is complete."""
        available = [str(AgentId.TRANSACTION_AGENT), str(AgentId.SUPPORT_AGENT)]
        unavailable: list[str] = []
        supported_events = [
            str(EventType.TRANSACTION_INITIATED),
            str(EventType.SUPPORT_TICKET),
            str(EventType.PASSWORD_RESET),
            str(EventType.MFA_CHALLENGE),
        ]
        unsupported_events: list[str] = []

        if str(EventType.LOGIN_ATTEMPT) in self._external_adapters:
            available.append(str(AgentId.LOGIN_AGENT))
            supported_events.append(str(EventType.LOGIN_ATTEMPT))
        else:
            unavailable.append(str(AgentId.LOGIN_AGENT))
            unsupported_events.append(str(EventType.LOGIN_ATTEMPT))

        if str(EventType.DEVICE_CHANGE) in self._external_adapters:
            available.append(str(AgentId.DEVICE_AGENT))
            supported_events.append(str(EventType.DEVICE_CHANGE))
        else:
            unavailable.append(str(AgentId.DEVICE_AGENT))
            unsupported_events.append(str(EventType.DEVICE_CHANGE))

        return AgentCoverageSummary(
            partial_coverage=len(unavailable) > 0,
            available_agents=sorted(available),
            unavailable_agents=sorted(unavailable),
            supported_event_types=sorted(supported_events),
            unsupported_event_types=sorted(unsupported_events),
        )

    def validate_coverage_requirement(self, *, require_all_agents: bool) -> None:
        """Fail explicitly if full 4-agent coverage was requested but Dev 1 adapters are absent."""
        if not require_all_agents:
            return
        cov = self.coverage_summary()
        if cov.unavailable_agents:
            raise MissingAgentCoverageError(
                "Full agent coverage required, but adapters are unavailable for: "
                + ", ".join(cov.unavailable_agents)
            )

    def is_event_supported(self, event: EventContract) -> bool:
        et = str(event.event_type)
        if et in {
            str(EventType.TRANSACTION_INITIATED),
            str(EventType.SUPPORT_TICKET),
            str(EventType.PASSWORD_RESET),
            str(EventType.MFA_CHALLENGE),
        }:
            return True
        return et in self._external_adapters

    def execute(
        self,
        *,
        event: EventContract,
        tx_context: TransactionContext,
        sup_context: SupportContext,
        prior_events: Sequence[EventContract],
        shared_memory_records: Sequence[MemoryRecord],
    ) -> AgentExecutionOutcome:
        """Execute the matching agent adapter and strictly validate emitted signals."""
        et = str(event.event_type)

        if et == str(EventType.TRANSACTION_INITIATED):
            target_agent: AgentId = AgentId.TRANSACTION_AGENT
            try:
                raw_signals = self._transaction_agent.analyze(event, context=tx_context)
            except Exception as exc:
                return AgentExecutionOutcome(
                    agent_id=target_agent,
                    execution_status="agent_error",
                    signals=[],
                    error_message=f"TransactionAgent failed: {exc}",
                )
        elif et in {
            str(EventType.SUPPORT_TICKET),
            str(EventType.PASSWORD_RESET),
            str(EventType.MFA_CHALLENGE),
        }:
            target_agent = AgentId.SUPPORT_AGENT
            try:
                raw_signals = self._support_agent.analyze(event, context=sup_context)
            except Exception as exc:
                return AgentExecutionOutcome(
                    agent_id=target_agent,
                    execution_status="agent_error",
                    signals=[],
                    error_message=f"SupportAgent failed: {exc}",
                )
        elif et in self._external_adapters:
            adapter = self._external_adapters[et]
            target_agent = adapter.agent_id
            try:
                raw_signals = adapter.analyze(
                    event,
                    prior_events=prior_events,
                    shared_memory_records=shared_memory_records,
                )
            except Exception as exc:
                return AgentExecutionOutcome(
                    agent_id=target_agent,
                    execution_status="agent_error",
                    signals=[],
                    error_message=f"External adapter {target_agent} failed: {exc}",
                )
        else:
            expected_missing = (
                AgentId.LOGIN_AGENT
                if et == str(EventType.LOGIN_ATTEMPT)
                else AgentId.DEVICE_AGENT
            )
            return AgentExecutionOutcome(
                agent_id=expected_missing,
                execution_status="unsupported_agent_missing",
                signals=[],
                error_message=None,
            )

        validated: list[SignalContract] = []
        for sig in raw_signals:
            checked = SignalContract.model_validate(sig.model_dump(mode="python"))
            if checked.event_id != event.event_id or checked.account_id != event.account_id:
                return AgentExecutionOutcome(
                    agent_id=target_agent,
                    execution_status="agent_error",
                    signals=[],
                    error_message="Emitted signal event_id/account_id mismatch.",
                )
            validate_contract_roundtrip("signal", checked)
            validated.append(checked)

        return AgentExecutionOutcome(
            agent_id=target_agent,
            execution_status="executed",
            signals=validated,
        )
