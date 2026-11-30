"use client";

import { useQueries } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useAuth } from "@/providers/auth-provider";
import { JsonViewer } from "@/components/ui/json-viewer";
import { MetricCard, MetricGrid } from "@/components/ui/metric-card";
import { ObjectTable } from "@/components/ui/object-table";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { formatDate, formatPercent } from "@/lib/utils";
import type { EvaluationCaseResult, EvaluationExecution } from "@/types/domain";

export default function ExecutionDetailPage() {
  const { user, role } = useAuth();
  const { executionId } = useParams<{ executionId: string }>();
  const isAdministrator = (role ?? user?.role) === "administrator";
  const [execution, results] = useQueries({ queries: [
    { queryKey: ["evaluation-execution", executionId], queryFn: () => apiRequest<EvaluationExecution>(`/evaluations/executions/${executionId}`), enabled: isAdministrator },
    { queryKey: ["evaluation-results", executionId], queryFn: () => apiRequest<EvaluationCaseResult[]>(`/evaluations/executions/${executionId}/results`, { query: { limit: 100, offset: 0 } }), enabled: isAdministrator },
  ] });
  if (!isAdministrator) return <ErrorState title="Forbidden" detail="Evaluation execution details require an Administrator role." />;
  if (execution.isLoading) return <LoadingSkeleton />;
  if (execution.isError) return <ErrorState title="Execution unavailable" detail={execution.error.message} retry={() => execution.refetch()} />;
  const data = execution.data!;
  const passRate = data.total_cases ? data.passed_cases / data.total_cases : 0;
  return <><PageHeader eyebrow="Evaluation execution" title={`Run ${executionId.slice(0, 8)}`} description={`Started ${formatDate(data.started_at)} · Completed ${formatDate(data.completed_at)}`} actions={<StatusBadge value={data.status} />} />
    <MetricGrid><MetricCard label="Total cases" value={data.total_cases} /><MetricCard label="Passed" value={data.passed_cases} tone="good" /><MetricCard label="Failed / errors" value={`${data.failed_cases} / ${data.error_cases}`} tone={data.failed_cases || data.error_cases ? "danger" : "good"} /><MetricCard label="Pass rate" value={formatPercent(passRate)} /></MetricGrid>
    <div className="mt-5 grid gap-5 xl:grid-cols-2"><JsonViewer value={data.aggregate_metrics_json} label="Aggregate metrics" /><JsonViewer value={data.configuration_json} label="Execution configuration" /></div>
    <section className="mt-7"><h2 className="mb-3 text-lg font-extrabold">Case results</h2>{results.isLoading ? <LoadingSkeleton /> : results.isError ? <ErrorState retry={() => results.refetch()} /> : <ObjectTable rows={(results.data ?? []) as unknown as Array<Record<string, unknown>>} columns={["status", "evaluation_case_id", "actual_intent", "actual_risk_level", "actual_requires_approval", "actual_queue", "latency_ms", "error_code", "comparison_json"]} />}</section>
  </>;
}
