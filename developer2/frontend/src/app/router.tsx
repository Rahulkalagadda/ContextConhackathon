import { Navigate, Route, Routes } from "react-router-dom";
import { EmptyState } from "@/components/common/StatePanels";
import { AppShell } from "@/components/layout/AppShell";
import { BenchmarkExperimentPage } from "@/features/benchmark-lab/BenchmarkExperimentPage";
import { BenchmarkOverviewPage } from "@/features/benchmark-lab/BenchmarkOverviewPage";
import { BenchmarkRunDetailPage } from "@/features/benchmark-lab/BenchmarkRunDetailPage";
import { EvaluationReportPage } from "@/features/benchmark-lab/EvaluationReportPage";
import { AuditDetailPage } from "@/features/decision-audit/AuditDetailPage";
import { AuditListPage } from "@/features/decision-audit/AuditListPage";
import { InvestigationDetailPage } from "@/features/investigations/InvestigationDetailPage";
import { InvestigationListPage } from "@/features/investigations/InvestigationListPage";

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to="/investigations" replace />} />
        <Route path="/investigations" element={<InvestigationListPage />} />
        <Route
          path="/investigations/:investigationId"
          element={<InvestigationDetailPage />}
        />
        <Route path="/audit" element={<AuditListPage />} />
        <Route path="/audit/:traceId" element={<AuditDetailPage />} />
        <Route path="/audits" element={<Navigate to="/audit" replace />} />
        <Route path="/benchmarks" element={<BenchmarkOverviewPage />} />
        <Route
          path="/benchmarks/runs/:runId"
          element={<BenchmarkRunDetailPage />}
        />
        <Route
          path="/benchmarks/experiments/:experimentId"
          element={<BenchmarkExperimentPage />}
        />
        <Route
          path="/benchmarks/evaluations/:reportId"
          element={<EvaluationReportPage />}
        />
        <Route
          path="*"
          element={
            <EmptyState
              title="Page not found"
              description="The requested route does not exist in TrailGuard Developer 2."
            />
          }
        />
      </Route>
    </Routes>
  );
}
