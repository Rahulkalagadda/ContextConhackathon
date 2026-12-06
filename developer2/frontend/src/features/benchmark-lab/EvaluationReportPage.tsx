import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Download } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AbComparisonChart } from "@/components/charts/AbComparisonChart";
import {
  CopyableId,
  EmptyState,
  ErrorState,
  LoadingState,
  StatCard,
} from "@/components/common/StatePanels";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ApiClientError } from "@/lib/api-client";
import {
  formatMetricNumber,
  formatMetricRatio,
  formatUtcTimestamp,
  labelize,
  truncateId,
} from "@/lib/formatters";
import type { SingleRunEvaluation } from "@/types/api";
import { exportEvaluationReport, getEvaluationReport } from "./evaluation-api";

const PERCENT_METRICS = new Set([
  "precision",
  "recall",
  "false_positive_rate",
  "attack_detection_rate",
  "pre_takeover_detection_rate",
  "retrieval_success_rate",
  "query_execution_success_rate",
]);

function formatMetricCell(metricName: string, value: number | null): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "N/A";
  }
  if (PERCENT_METRICS.has(metricName)) {
    return `${formatMetricRatio(value, 1)} (${formatMetricNumber(value, 3)})`;
  }
  return formatMetricNumber(value, 3);
}

function ConfusionMatrixCard({
  title,
  evalData,
}: {
  title: string;
  evalData: SingleRunEvaluation;
}) {
  const cm = evalData.classification.confusion_matrix;
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
        <StatusBadge value={evalData.mode} />
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 text-center font-mono text-xs">
        <div className="rounded border border-emerald-500/30 bg-emerald-500/10 p-3">
          <div className="text-[11px] uppercase text-emerald-300/80">
            True Positive (TP)
          </div>
          <div className="mt-1 text-lg font-semibold text-emerald-200">
            {cm.tp}
          </div>
        </div>
        <div className="rounded border border-amber-500/30 bg-amber-500/10 p-3">
          <div className="text-[11px] uppercase text-amber-300/80">
            False Positive (FP)
          </div>
          <div className="mt-1 text-lg font-semibold text-amber-200">
            {cm.fp}
          </div>
        </div>
        <div className="rounded border border-rose-500/30 bg-rose-500/10 p-3">
          <div className="text-[11px] uppercase text-rose-300/80">
            False Negative (FN)
          </div>
          <div className="mt-1 text-lg font-semibold text-rose-200">
            {cm.fn}
          </div>
        </div>
        <div className="rounded border border-slate-700 bg-slate-800/70 p-3">
          <div className="text-[11px] uppercase text-slate-400">
            True Negative (TN)
          </div>
          <div className="mt-1 text-lg font-semibold text-slate-100">
            {cm.tn}
          </div>
        </div>
      </div>

      <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
        <div className="rounded border border-slate-800 bg-slate-950/60 px-2.5 py-1.5">
          <dt className="text-[11px] text-slate-400">Evaluated / Excluded</dt>
          <dd className="font-mono text-slate-200">
            {cm.evaluated_targets} / {cm.excluded_targets}
          </dd>
        </div>
        <div className="rounded border border-slate-800 bg-slate-950/60 px-2.5 py-1.5">
          <dt className="text-[11px] text-slate-400">
            Supported / Unsupported Events
          </dt>
          <dd className="font-mono text-slate-200">
            {cm.supported_events} / {cm.unsupported_events}
          </dd>
        </div>
        <div className="rounded border border-slate-800 bg-slate-950/60 px-2.5 py-1.5">
          <dt className="text-[11px] text-slate-400">Actionable Signals</dt>
          <dd className="font-mono text-slate-200">
            {evalData.actionable_signal_count}
          </dd>
        </div>
        <div className="rounded border border-slate-800 bg-slate-950/60 px-2.5 py-1.5">
          <dt className="text-[11px] text-slate-400">Monitoring-Only Signals</dt>
          <dd className="font-mono text-slate-200">
            {evalData.monitoring_only_signal_count}
          </dd>
        </div>
      </dl>

      {Object.keys(cm.exclusion_reasons).length > 0 ? (
        <div className="mt-3 text-[11px] text-slate-400">
          Exclusion reasons:{" "}
          <span className="font-mono text-slate-300">
            {Object.entries(cm.exclusion_reasons)
              .map(([k, v]) => `${k}=${v}`)
              .join(", ")}
          </span>
        </div>
      ) : null}
    </div>
  );
}

export function EvaluationReportPage() {
  const { reportId = "" } = useParams<{ reportId: string }>();
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportingFormat, setExportingFormat] = useState<string | null>(null);

  const reportQuery = useQuery({
    queryKey: ["evaluation-report", reportId],
    queryFn: ({ signal }) => getEvaluationReport(reportId, signal),
    enabled: Boolean(reportId),
  });

  const handleExport = async (format: "json" | "csv" | "markdown") => {
    setExportError(null);
    setExportingFormat(format);
    try {
      const { content, filename, contentType } = await exportEvaluationReport(
        reportId,
        format,
      );
      const blob = new Blob([content], { type: contentType });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(
        err instanceof ApiClientError
          ? err.message
          : err instanceof Error
            ? err.message
            : `Failed to export ${format.toUpperCase()} report.`,
      );
    } finally {
      setExportingFormat(null);
    }
  };

  if (reportQuery.isLoading) {
    return (
      <LoadingState
        label={`Loading evaluation report ${reportId}...`}
        rows={6}
      />
    );
  }

  if (reportQuery.isError) {
    return (
      <ErrorState
        title="Failed to load evaluation report"
        message={
          reportQuery.error instanceof Error
            ? reportQuery.error.message
            : "Request to /api/v1/benchmarks/evaluations/:id failed."
        }
        onRetry={() => void reportQuery.refetch()}
      />
    );
  }

  const report = reportQuery.data;
  if (!report) {
    return (
      <EmptyState
        title="Evaluation report not found"
        description={`No evaluation report exists for ${reportId}.`}
      />
    );
  }

  const noMem = report.no_memory_evaluation;
  const sharedMem = report.shared_memory_evaluation;

  return (
    <div className="space-y-6">
      {/* Header + Export buttons */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link
            to={`/benchmarks/experiments/${report.experiment_id}`}
            className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Experiment {truncateId(report.experiment_id, 20)}
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-2.5">
            <h1 className="font-mono text-lg font-semibold text-slate-50">
              {report.report_id}
            </h1>
            <StatusBadge
              value={
                report.coverage_status === "partial_coverage"
                  ? "partial"
                  : "resolved"
              }
              label={report.coverage_status}
            />
            <StatusBadge
              value={
                report.ground_truth_integrity_status === "isolated"
                  ? "resolved"
                  : "partial"
              }
              label={`gt:${report.ground_truth_integrity_status}`}
            />
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Dataset <span className="font-mono text-slate-200">{report.dataset_id}</span>{" "}
            · SHA-256 <CopyableId value={report.dataset_sha256} maxLen={16} /> ·
            Generated {formatUtcTimestamp(report.generated_at)} · Evaluation v
            {report.evaluation_version}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(["json", "csv", "markdown"] as const).map((fmt) => (
            <button
              key={fmt}
              type="button"
              disabled={exportingFormat !== null}
              onClick={() => void handleExport(fmt)}
              className="inline-flex items-center gap-1.5 rounded border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              {exportingFormat === fmt
                ? `Exporting ${fmt.toUpperCase()}...`
                : `Export ${fmt === "markdown" ? "MD" : fmt.toUpperCase()}`}
            </button>
          ))}
        </div>
      </div>

      {exportError ? (
        <ErrorState title="Report export failed" message={exportError} />
      ) : null}

      {/* Top KPI Cards */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Attack Detection (No Mem -> Shared)"
          value={`${formatMetricRatio(noMem.scenario_metrics.attack_detection_rate)} -> ${formatMetricRatio(sharedMem.scenario_metrics.attack_detection_rate)}`}
          hint={`${sharedMem.scenario_metrics.detected_attack_scenarios}/${sharedMem.scenario_metrics.evaluable_attack_scenarios} evaluable scenarios`}
          tone="blue"
        />
        <StatCard
          label="Precision (No Mem -> Shared)"
          value={`${formatMetricRatio(noMem.classification.precision)} -> ${formatMetricRatio(sharedMem.classification.precision)}`}
        />
        <StatCard
          label="Recall (No Mem -> Shared)"
          value={`${formatMetricRatio(noMem.classification.recall)} -> ${formatMetricRatio(sharedMem.classification.recall)}`}
        />
        <StatCard
          label="Cross-Acct Consumed (Shared Mem)"
          value={String(
            sharedMem.memory_metrics.cross_account_consumed_by_agent_count,
          )}
          hint={`${sharedMem.memory_metrics.cross_account_retrieval_count} raw cross-account retrievals`}
          tone="emerald"
        />
      </div>

      {/* Chart + Comparison Table */}
      <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
        <h2 className="text-sm font-semibold text-slate-100">
          Rate Metrics Comparison (No Memory vs Shared Memory)
        </h2>
        <div className="mt-3">
          <AbComparisonChart comparisonResults={report.comparison_results} />
        </div>
      </section>

      <section className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900/60">
        <div className="border-b border-slate-800 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-100">
            Full Metric Delta Table
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-950/70 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                <th className="px-4 py-3">Metric</th>
                <th className="px-4 py-3">No Memory</th>
                <th className="px-4 py-3">Shared Memory</th>
                <th className="px-4 py-3">Absolute Delta</th>
                <th className="px-4 py-3">Relative %</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {report.comparison_results.map((row) => (
                <tr key={row.metric_name} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2.5 font-medium text-slate-200">
                    {labelize(row.metric_name)}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-slate-300">
                    {formatMetricCell(row.metric_name, row.no_memory_value)}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-slate-100">
                    {formatMetricCell(row.metric_name, row.shared_memory_value)}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-slate-300">
                    {row.absolute_difference === null
                      ? "N/A"
                      : `${row.absolute_difference > 0 ? "+" : ""}${formatMetricNumber(row.absolute_difference, 3)}`}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-slate-300">
                    {row.relative_percent_difference === null
                      ? "N/A"
                      : `${row.relative_percent_difference > 0 ? "+" : ""}${formatMetricNumber(row.relative_percent_difference, 1)}%`}
                  </td>
                  <td className="px-4 py-2.5">
                    <StatusBadge value={row.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Confusion Matrices */}
      <div className="grid gap-4 md:grid-cols-2">
        <ConfusionMatrixCard
          title="No Memory Confusion Matrix"
          evalData={noMem}
        />
        <ConfusionMatrixCard
          title="Shared Memory Confusion Matrix"
          evalData={sharedMem}
        />
      </div>

      {/* Scenario Timing & Memory Consumption */}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">
            Scenario Timing & Event-Time Detection Latency
          </h2>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                  <th className="py-2 pr-3">Timing Metric</th>
                  <th className="py-2 pr-3">No Memory</th>
                  <th className="py-2">Shared Memory</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono">
                <tr>
                  <td className="py-2 pr-3 font-sans text-slate-300">
                    Evaluable / Total Attack Scenarios
                  </td>
                  <td className="py-2 pr-3 text-slate-200">
                    {noMem.scenario_metrics.evaluable_attack_scenarios} /{" "}
                    {noMem.scenario_metrics.total_attack_scenarios}
                  </td>
                  <td className="py-2 text-slate-200">
                    {sharedMem.scenario_metrics.evaluable_attack_scenarios} /{" "}
                    {sharedMem.scenario_metrics.total_attack_scenarios}
                  </td>
                </tr>
                <tr>
                  <td className="py-2 pr-3 font-sans text-slate-300">
                    Pre-Takeover Detection Rate
                  </td>
                  <td className="py-2 pr-3 text-slate-200">
                    {formatMetricRatio(
                      noMem.scenario_metrics.pre_takeover_detection_rate,
                      3,
                    )}
                  </td>
                  <td className="py-2 text-slate-200">
                    {formatMetricRatio(
                      sharedMem.scenario_metrics.pre_takeover_detection_rate,
                      3,
                    )}
                  </td>
                </tr>
                <tr>
                  <td className="py-2 pr-3 font-sans text-slate-300">
                    Early Detection Steps (Mean / Median)
                  </td>
                  <td className="py-2 pr-3 text-slate-200">
                    {formatMetricNumber(
                      noMem.scenario_metrics.early_detection_steps_mean,
                    )}{" "}
                    /{" "}
                    {formatMetricNumber(
                      noMem.scenario_metrics.early_detection_steps_median,
                    )}
                  </td>
                  <td className="py-2 text-slate-200">
                    {formatMetricNumber(
                      sharedMem.scenario_metrics.early_detection_steps_mean,
                    )}{" "}
                    /{" "}
                    {formatMetricNumber(
                      sharedMem.scenario_metrics.early_detection_steps_median,
                    )}
                  </td>
                </tr>
                <tr>
                  <td className="py-2 pr-3 font-sans text-slate-300">
                    Event-Time Latency Sec (Mean / Median)
                  </td>
                  <td className="py-2 pr-3 text-slate-200">
                    {formatMetricNumber(
                      noMem.scenario_metrics.detection_latency_seconds_mean,
                      1,
                    )}{" "}
                    /{" "}
                    {formatMetricNumber(
                      noMem.scenario_metrics.detection_latency_seconds_median,
                      1,
                    )}
                  </td>
                  <td className="py-2 text-slate-200">
                    {formatMetricNumber(
                      sharedMem.scenario_metrics.detection_latency_seconds_mean,
                      1,
                    )}{" "}
                    /{" "}
                    {formatMetricNumber(
                      sharedMem.scenario_metrics
                        .detection_latency_seconds_median,
                      1,
                    )}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-[11px] text-slate-400">
            Processing latency status:{" "}
            <code className="font-mono text-slate-300">
              {sharedMem.scenario_metrics.processing_latency_status}
            </code>
          </p>
        </section>

        <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">
            Memory Retrieval vs Usable Agent Consumption
          </h2>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                  <th className="py-2 pr-3">Memory Metric</th>
                  <th className="py-2 pr-3">No Memory</th>
                  <th className="py-2">Shared Memory</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono">
                <tr>
                  <td className="py-2 pr-3 font-sans text-slate-300">
                    Retrieval Queries (With Records / Total)
                  </td>
                  <td className="py-2 pr-3 text-slate-200">
                    {noMem.memory_metrics.queries_with_records} /{" "}
                    {noMem.memory_metrics.total_retrieval_queries}
                  </td>
                  <td className="py-2 text-slate-200">
                    {sharedMem.memory_metrics.queries_with_records} /{" "}
                    {sharedMem.memory_metrics.total_retrieval_queries}
                  </td>
                </tr>
                <tr>
                  <td className="py-2 pr-3 font-sans text-slate-300">
                    Retrieval Hit Rate (With Records)
                  </td>
                  <td className="py-2 pr-3 text-slate-200">
                    {formatMetricRatio(
                      noMem.memory_metrics.retrieval_success_rate,
                      3,
                    )}
                  </td>
                  <td className="py-2 text-slate-200">
                    {formatMetricRatio(
                      sharedMem.memory_metrics.retrieval_success_rate,
                      3,
                    )}
                  </td>
                </tr>
                <tr>
                  <td className="py-2 pr-3 font-sans text-slate-300">
                    Retrievals With Usable Context
                  </td>
                  <td className="py-2 pr-3 text-slate-200">
                    {noMem.memory_metrics.retrievals_with_usable_context}
                  </td>
                  <td className="py-2 text-slate-200">
                    {sharedMem.memory_metrics.retrievals_with_usable_context}
                  </td>
                </tr>
                <tr>
                  <td className="py-2 pr-3 font-sans text-slate-300">
                    Cross-Account Retrieved / Consumed
                  </td>
                  <td className="py-2 pr-3 text-slate-200">
                    {noMem.memory_metrics.cross_account_retrieval_count} /{" "}
                    {noMem.memory_metrics.cross_account_consumed_by_agent_count}
                  </td>
                  <td className="py-2 text-slate-200">
                    {sharedMem.memory_metrics.cross_account_retrieval_count} /{" "}
                    {
                      sharedMem.memory_metrics
                        .cross_account_consumed_by_agent_count
                    }
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-[11px] text-slate-400">
            Raw memory retrieval counts adapter hits; Usable Agent Context and
            Cross-Account Consumed count only records actually mapped into an
            agent&apos;s evaluation input schema.
          </p>
        </section>
      </div>

      {/* Coverage & Known Limitations */}
      <section className="rounded-lg border border-amber-500/30 bg-amber-950/15 p-4">
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <div className="min-w-0 flex-1 space-y-3">
            <h2 className="text-sm font-semibold text-amber-200">
              Coverage Scope & Known Limitations
            </h2>
            <div className="grid gap-3 text-xs sm:grid-cols-2">
              <div className="rounded border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] uppercase text-slate-400">
                  Available / Unavailable Agents
                </div>
                <div className="mt-1 font-mono text-slate-200">
                  Available:{" "}
                  {sharedMem.coverage.available_agents.join(", ") || "None"}
                </div>
                <div className="mt-1 font-mono text-slate-400">
                  Unavailable:{" "}
                  {sharedMem.coverage.unavailable_agents.join(", ") || "None"}
                </div>
              </div>
              <div className="rounded border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] uppercase text-slate-400">
                  Unevaluable Scenarios
                </div>
                {sharedMem.coverage.unevaluable_scenarios.length === 0 ? (
                  <div className="mt-1 font-mono text-slate-300">
                    0 unevaluable scenarios
                  </div>
                ) : (
                  <ul className="mt-1 space-y-1 font-mono text-[11px] text-slate-300">
                    {sharedMem.coverage.unevaluable_scenarios.map((item, i) => (
                      <li key={i}>
                        {Object.entries(item)
                          .map(([k, v]) => `${k}: ${v}`)
                          .join(" | ")}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            <div>
              <div className="text-xs font-medium text-amber-100">
                Recorded Known Limitations ({report.known_limitations.length})
              </div>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-amber-100/85">
                {report.known_limitations.map((lim, idx) => (
                  <li key={idx}>{lim}</li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
