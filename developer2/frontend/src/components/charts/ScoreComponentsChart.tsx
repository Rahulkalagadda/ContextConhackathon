import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export function ScoreComponentsChart({
  scoreComponents,
}: {
  scoreComponents: Record<string, number>;
}) {
  const data = Object.entries(scoreComponents)
    .map(([name, value]) => ({ name, value }))
    .sort((a, b) => b.value - a.value);

  if (data.length === 0) {
    return (
      <p className="text-xs text-slate-400">
        No score components were recorded for this decision audit trace.
      </p>
    );
  }

  return (
    <div className="space-y-2">
      <div className="h-56 w-full min-w-0">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 6, right: 20, left: 20, bottom: 6 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis
              type="number"
              tick={{ fill: "#94a3b8", fontSize: 11 }}
              stroke="#334155"
            />
            <YAxis
              type="category"
              dataKey="name"
              width={150}
              tick={{ fill: "#e2e8f0", fontSize: 11 }}
              stroke="#334155"
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "#0f172a",
                borderColor: "#334155",
                color: "#f1f5f9",
                fontSize: "12px",
              }}
            />
            <Bar dataKey="value" fill="#38bdf8" radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="text-[11px] text-slate-400">
        Note: Score components reflect individual persisted rule contributions
        and are not assumed to sum directly to an investigation risk score
        unless explicitly guaranteed by the scoring engine.
      </p>
    </div>
  );
}
