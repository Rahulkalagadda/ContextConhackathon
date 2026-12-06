"""Explicit partial agent coverage reporting for Phase 7 evaluations."""

from __future__ import annotations

from app.benchmark.agent_executor import AgentCoverageSummary
from app.evaluation.models import ConfusionMatrix, EvaluationCoverageReport


def build_coverage_report(
    agent_coverage: AgentCoverageSummary,
    confusion_matrix: ConfusionMatrix,
    unevaluable_scenarios: list[dict[str, str]],
) -> EvaluationCoverageReport:
    """Build explicit coverage summary without claiming unsupported 4-agent completeness."""
    return EvaluationCoverageReport(
        partial_coverage=agent_coverage.partial_coverage,
        coverage_status=(
            "partial_coverage" if agent_coverage.partial_coverage else "full_coverage"
        ),
        available_agents=list(agent_coverage.available_agents),
        unavailable_agents=list(agent_coverage.unavailable_agents),
        supported_event_count=confusion_matrix.supported_events,
        unsupported_event_count=confusion_matrix.unsupported_events,
        unevaluable_scenarios=unevaluable_scenarios,
    )
