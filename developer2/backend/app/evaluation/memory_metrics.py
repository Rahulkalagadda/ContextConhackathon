"""Memory retrieval and context-consumption evaluation metrics."""

from __future__ import annotations

from collections.abc import Sequence

from app.benchmark.results import ReplayTraceRecord
from app.evaluation.metrics import safe_divide
from app.evaluation.models import MemoryEvaluationMetrics


def compute_memory_metrics(traces: Sequence[ReplayTraceRecord]) -> MemoryEvaluationMetrics:
    """Summarize memory queries, hit rate, cross-account retrievals, and actual agent usage."""
    enabled_traces = [t for t in traces if t.retrieval.enabled]
    total_queries = len(enabled_traces)
    successful_queries = sum(
        1
        for t in enabled_traces
        if t.retrieval.status in {"retrieved_with_records", "retrieved_empty"}
    )
    queries_with_records = sum(
        1 for t in enabled_traces if t.retrieval.status == "retrieved_with_records"
    )
    total_records_retrieved = sum(t.retrieval.retrieved_count for t in enabled_traces)
    cross_account_retrievals = sum(
        t.context_provenance.cross_account_memory_count for t in enabled_traces
    )
    usable_context = sum(
        1 for t in enabled_traces if t.context_provenance.memory_records_mapped_to_agent > 0
    )

    return MemoryEvaluationMetrics(
        total_retrieval_queries=total_queries,
        successful_queries=successful_queries,
        queries_with_records=queries_with_records,
        retrieval_success_rate=safe_divide(queries_with_records, total_queries),
        query_execution_success_rate=safe_divide(successful_queries, total_queries),
        average_records_retrieved=safe_divide(total_records_retrieved, total_queries),
        cross_account_retrieval_count=cross_account_retrievals,
        retrievals_with_usable_context=usable_context,
        cross_account_consumed_by_agent_count=0,
    )
