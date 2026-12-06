import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatMetricRatio, labelize } from "@/lib/formatters";
import type { MetricDelta } from "@/types/api";

const RATE_METRICS = new Set([
  "precision",
  "recall",
  "false_positive_rate",
  "attack_detection_rate",
  "pre_takeover_detection_rate",
]);

interface ChartDatum {
  metricKey: string;
  label: string;
  no_memory_pct: number | null;
  shared_memory_pct: number | null;
  no_memory_raw: number | null;
  shared_memory_raw: number | null;
}

export function AbComparisonChart({
  comparisonResults,
}: {
  comparisonResults: MetricDelta[];
}) {
  const data: ChartDatum[] = comparisonResults
    .filter((item) => RATE_METRICS.has(item.metric_name))
    .map((item) => ({
      metricKey: item.metric_name,
      label: labelize(item.metric_name),
      no_memory_pct:
        item.no_memory_value === null
          ? null
          : Number((item.no_memory_value * 100).toFixed(2)),
      shared_memory_pct:
        item.shared_memory_value === null
          ? null
          : Number((item.shared_memory_value * 100).toFixed(2)),
      no_memory_raw: item.no_memory_value,
      shared_memory_raw: item.shared_memory_value,
    }));

  if (data.length === 0) {
    return (
      <p className="text-xs text-slate-400">
        No comparable rate metrics were included in this evaluation report.
      </p>
    );
  }

  return (
    <div className="space-y-2">
      <div className="h-72 w-full min-w-0">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            margin={{ top: 10, right: 20, left: 10, bottom: 20 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis
              dataKey="label"
              tick={{ fill: "#cbd5e1", fontSize: 11 }}
              stroke="#334155"
              interval={0}
              angle={-10}
              textAnchor="end"
              height={48}
            />
            <YAxis
              domain={[0, 100]}
              tickFormatter={(v: number) => `${v}%`}
              tick={{ fill: "#94a3b8", fontSize: 11 }}
              stroke="#334155"
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "#0f172a",
                borderColor: "#334155",
                color: "#f1f5f9",
                fontSize: "12px",
              }}
              formatter={(_value: unknown, name: string, item) => {
                const payload = item?.payload as ChartDatum | undefined;
                if (name === "No Memory") {
                  return [
                    payload?.no_memory_raw === null
                      ? "N/A"
                      : formatMetricRatio(payload?.no_memory_raw ?? null, 1),
                    name,
                  ];
                }
                return [
                  payload?.shared_memory_raw === null
                    ? "N/A"
                    : formatMetricRatio(payload?.shared_memory_raw ?? null, 1),
                  name,
                ];
              }}
            />
            <Legend
              wrapperStyle={{ fontSize: "12px", color: "#cbd5e1" }}
            />
            <Bar
              dataKey="no_memory_pct"
              name="No Memory"
              fill="#64748b"
              radius={[4, 4, 0, 0]}
            />
            <Bar
              dataKey="shared_memory_pct"
              name="Shared Memory"
              fill="#38bdf8"
              radius={[4, 4, 0, 0]}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="text-[11px] text-slate-400">
        Rate metrics plotted as percentages (0–100%). Any metric with null
        coverage in a mode is omitted from bar height and preserved as N/A in the
        comparison table below.
      </p>
    </div>
  );
}
