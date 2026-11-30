"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useAuth } from "@/providers/auth-provider";
import { IdLookup } from "@/components/ui/id-lookup";
import {
  PaginationControls,
  ResultCount,
  SearchInput,
  SelectFilter,
} from "@/components/ui/list-controls";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { formatDate, formatDuration, formatPercent, humanize } from "@/lib/utils";
import type { EvaluationExecutionListResponse } from "@/types/domain";
import { normalizeEvaluationExecutionList } from "@/features/evaluations/list-normalizers";

const STATUS_OPTIONS = ["pending", "running", "completed", "failed", "cancelled"].map((value) => ({ value, label: humanize(value) }));
const ERROR_OPTIONS = [
  { value: "true", label: "Has errors" },
  { value: "false", label: "No errors" },
];
const SORT_OPTIONS = [
  { value: "created_at", label: "Created" },
  { value: "started_at", label: "Started" },
  { value: "completed_at", label: "Completed" },
  { value: "status", label: "Status" },
  { value: "total_cases", label: "Total cases" },
  { value: "passed_cases", label: "Passed" },
  { value: "failed_cases", label: "Failed" },
  { value: "error_cases", label: "Errors" },
  { value: "pass_rate", label: "Pass rate" },
];
const ORDER_OPTIONS = [
  { value: "desc", label: "Descending" },
  { value: "asc", label: "Ascending" },
];

type ExecutionFilters = {
  page: number;
  page_size: number;
  search?: string;
  status?: string;
  dataset_id?: string;
  has_errors?: string;
  min_pass_rate?: string;
  max_pass_rate?: string;
  sort_by: string;
  sort_order: string;
};

function readFilters(searchParams: URLSearchParams): ExecutionFilters {
  return {
    page: Number(searchParams.get("page") ?? "1") || 1,
    page_size: Number(searchParams.get("page_size") ?? "25") || 25,
    search: searchParams.get("search") ?? undefined,
    status: searchParams.get("status") ?? undefined,
    dataset_id: searchParams.get("dataset_id") ?? undefined,
    has_errors: searchParams.get("has_errors") ?? undefined,
    min_pass_rate: searchParams.get("min_pass_rate") ?? undefined,
    max_pass_rate: searchParams.get("max_pass_rate") ?? undefined,
    sort_by: searchParams.get("sort_by") ?? "created_at",
    sort_order: searchParams.get("sort_order") ?? "desc",
  };
}

export default function ExecutionsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const filters = readFilters(searchParams);
  const { user, role } = useAuth();
  const isAdministrator = (role ?? user?.role) === "administrator";
  const query = useQuery({
    queryKey: ["evaluation-executions", filters],
    queryFn: async () =>
      normalizeEvaluationExecutionList(
        await apiRequest<EvaluationExecutionListResponse>("/evaluations/executions", { query: filters }),
      ),
    placeholderData: keepPreviousData,
    retry: 1,
    staleTime: 20_000,
    enabled: isAdministrator,
  });
  const forbidden = query.error && isApiError(query.error) && query.error.status === 403;

  const updateFilter = (key: keyof ExecutionFilters, value: string | number) => {
    const next = new URLSearchParams(searchParams.toString());
    if (value === "") next.delete(key);
    else next.set(key, String(value));
    if (key !== "page") next.set("page", "1");
    router.replace(`/dashboard/evaluations/executions?${next.toString()}`);
  };

  return (
    <>
      <PageHeader
        eyebrow="Regression evidence"
        title="Evaluation executions"
        description="Review deterministic evaluation executions, aggregate quality metrics, latency, failures, errors, and safety findings."
        onRefresh={() => query.refetch()}
      />

      {!isAdministrator ? (
        <ErrorState title="Forbidden" detail="Evaluation executions require an Administrator role." />
      ) : (
      <section className="mb-5 space-y-3">
        <div className="grid gap-3 lg:grid-cols-[minmax(16rem,1fr)_repeat(3,minmax(9rem,auto))]">
          <SearchInput value={filters.search ?? ""} onChange={(value) => updateFilter("search", value)} placeholder="Search execution, dataset, version, or user" />
          <SelectFilter label="Status" value={filters.status ?? ""} options={STATUS_OPTIONS} onChange={(value) => updateFilter("status", value)} />
          <SelectFilter label="Errors" value={filters.has_errors ?? ""} options={ERROR_OPTIONS} onChange={(value) => updateFilter("has_errors", value)} />
          <SelectFilter label="Sort" value={filters.sort_by} options={SORT_OPTIONS} onChange={(value) => updateFilter("sort_by", value)} />
        </div>
        <div className="grid gap-3 lg:grid-cols-[minmax(14rem,1fr)_repeat(3,minmax(9rem,auto))]">
          <label className="text-xs font-bold uppercase text-muted">Dataset ID<input className="field mt-1 h-10 min-h-0 text-sm normal-case" value={filters.dataset_id ?? ""} onChange={(event) => updateFilter("dataset_id", event.target.value)} placeholder="Dataset UUID" /></label>
          <label className="text-xs font-bold uppercase text-muted">Min pass rate<input className="field mt-1 h-10 min-h-0 text-sm normal-case" value={filters.min_pass_rate ?? ""} onChange={(event) => updateFilter("min_pass_rate", event.target.value)} placeholder="0.8" /></label>
          <label className="text-xs font-bold uppercase text-muted">Max pass rate<input className="field mt-1 h-10 min-h-0 text-sm normal-case" value={filters.max_pass_rate ?? ""} onChange={(event) => updateFilter("max_pass_rate", event.target.value)} placeholder="1" /></label>
          <SelectFilter label="Order" value={filters.sort_order} options={ORDER_OPTIONS} onChange={(value) => updateFilter("sort_order", value)} />
        </div>
      </section>
      )}

      {!isAdministrator ? null : query.isLoading ? (
        <LoadingSkeleton rows={5} />
      ) : forbidden ? (
        <ErrorState title="Forbidden" detail="This account cannot access regression evidence." />
      ) : query.isError ? (
        <ErrorState retry={() => query.refetch()} detail={isApiError(query.error) && query.error.status === 422 ? "One or more filters are invalid." : "The execution list endpoint did not return data."} />
      ) : query.data && query.data.items.length === 0 ? (
        <EmptyState title="No evaluation executions found" detail="Run an active dataset to generate execution evidence." />
      ) : query.data ? (
        <>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <ResultCount total={query.data.total} page={query.data.page} totalPages={query.data.total_pages} />
            <PaginationControls page={query.data.page} totalPages={query.data.total_pages} pageSize={query.data.page_size} onPageChange={(page) => updateFilter("page", page)} onPageSizeChange={(size) => updateFilter("page_size", size)} />
          </div>
          <div className="panel overflow-x-auto">
            <table>
              <thead>
                <tr>
                  <th>Execution</th>
                  <th>Dataset</th>
                  <th>Version</th>
                  <th>Status</th>
                  <th>Started</th>
                  <th>Completed</th>
                  <th>Duration</th>
                  <th>Total cases</th>
                  <th>Passed</th>
                  <th>Failed</th>
                  <th>Errors</th>
                  <th>Pass rate</th>
                  <th>Average latency</th>
                  <th>Triggered by</th>
                </tr>
              </thead>
              <tbody>
                {query.data.items.map((execution) => (
                  <tr key={execution.id}>
                    <td><Link className="font-mono text-sm font-bold text-[var(--accent)]" href={`/dashboard/evaluations/executions/${execution.id}`}>{execution.id.slice(0, 8)}</Link></td>
                    <td className="min-w-48 text-sm font-semibold">{execution.dataset_name}</td>
                    <td className="text-sm">{execution.dataset_version}</td>
                    <td><StatusBadge value={execution.status} /></td>
                    <td className="min-w-36 text-sm">{formatDate(execution.started_at)}</td>
                    <td className="min-w-36 text-sm">{formatDate(execution.completed_at)}</td>
                    <td className="text-sm">{formatDuration(execution.duration_ms)}</td>
                    <td className="text-sm font-bold">{execution.total_cases}</td>
                    <td className="text-sm">{execution.passed_cases}</td>
                    <td className="text-sm">{execution.failed_cases}</td>
                    <td className="text-sm">{execution.error_cases}</td>
                    <td className="text-sm">{execution.pass_rate == null ? "N/A" : formatPercent(execution.pass_rate)}</td>
                    <td className="text-sm">{execution.average_latency_ms == null ? "N/A" : formatDuration(execution.average_latency_ms)}</td>
                    <td className="min-w-36 text-sm">{execution.triggered_by_name ?? "Unknown"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}

      {isAdministrator && <div className="mt-6">
        <IdLookup label="Open execution by UUID" placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" routeBase="/dashboard/evaluations/executions" validationMessage="Enter a valid execution UUID." />
      </div>}
    </>
  );
}
