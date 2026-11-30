"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { IdLookup } from "@/components/ui/id-lookup";
import {
  PaginationControls,
  ResultCount,
  SearchInput,
  SelectFilter,
} from "@/components/ui/list-controls";
import { MetricCard, MetricGrid } from "@/components/ui/metric-card";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { useAnalytics } from "@/hooks/use-analytics";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { formatDate, formatDuration, formatPercent, humanize, timeAgo } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type { ApprovalListItem, ApprovalListResponse, ApprovalMetrics } from "@/types/domain";

const STATUS_OPTIONS = ["pending", "approved", "rejected", "cancelled"].map((value) => ({ value, label: humanize(value) }));
const RISK_OPTIONS = ["low", "medium", "high", "critical"].map((value) => ({ value, label: humanize(value) }));
const ACTION_OPTIONS = [
  "refund_recommendation",
  "return_replacement_recommendation",
  "payment_issue_recommendation",
  "cancellation_recommendation",
  "escalation_handoff",
].map((value) => ({ value, label: humanize(value) }));
const SORT_OPTIONS = [
  { value: "created_at", label: "Requested" },
  { value: "reviewed_at", label: "Reviewed" },
  { value: "status", label: "Status" },
  { value: "action_type", label: "Action" },
  { value: "risk_level", label: "Risk" },
];
const ORDER_OPTIONS = [
  { value: "desc", label: "Newest first" },
  { value: "asc", label: "Oldest first" },
];

type ApprovalFilters = {
  page: number;
  page_size: number;
  search?: string;
  status?: string;
  action_type?: string;
  risk_level?: string;
  ticket_id?: string;
  agent_run_id?: string;
  sort_by: string;
  sort_order: string;
};

function readFilters(searchParams: URLSearchParams): ApprovalFilters {
  return {
    page: Number(searchParams.get("page") ?? "1") || 1,
    page_size: Number(searchParams.get("page_size") ?? "25") || 25,
    search: searchParams.get("search") ?? undefined,
    status: searchParams.get("status") ?? undefined,
    action_type: searchParams.get("action_type") ?? undefined,
    risk_level: searchParams.get("risk_level") ?? undefined,
    ticket_id: searchParams.get("ticket_id") ?? undefined,
    agent_run_id: searchParams.get("agent_run_id") ?? undefined,
    sort_by: searchParams.get("sort_by") ?? "created_at",
    sort_order: searchParams.get("sort_order") ?? "desc",
  };
}

function approvalActionLabel(approval: ApprovalListItem) {
  return approval.action_type ? humanize(approval.action_type) : "Recommendation review";
}

function riskCopy(risk?: string | null) {
  if (risk === "critical") return "Critical risk: senior review recommended";
  if (risk === "high") return "High risk: inspect policy evidence before deciding";
  if (risk === "medium") return "Medium risk: verify customer context";
  if (risk === "low") return "Low risk: standard oversight";
  return "Risk not scored by backend";
}

export default function ApprovalsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const filters = readFilters(searchParams);
  const { user, role } = useAuth();
  const effectiveRole = role ?? user?.role;
  const isSupervisorOrAdmin = effectiveRole === "supervisor" || effectiveRole === "administrator";

  useEffect(() => {
    if (effectiveRole === "support_agent") {
      router.replace("/dashboard/tickets?notice=approval_access_restricted");
    }
  }, [effectiveRole, router]);

  const analyticsQuery = useAnalytics<ApprovalMetrics>("approvals", undefined, { enabled: isSupervisorOrAdmin });
  const listQuery = useQuery({
    queryKey: ["approvals", filters],
    queryFn: () => apiRequest<ApprovalListResponse>("/approvals", { query: filters }),
    placeholderData: keepPreviousData,
    retry: 1,
    staleTime: 15_000,
    enabled: isSupervisorOrAdmin,
  });
  const forbidden = listQuery.error && isApiError(listQuery.error) && listQuery.error.status === 403;

  const updateFilter = (key: keyof ApprovalFilters, value: string | number) => {
    const next = new URLSearchParams(searchParams.toString());
    if (value === "") next.delete(key);
    else next.set(key, String(value));
    if (key !== "page") next.set("page", "1");
    router.replace(`/dashboard/approvals?${next.toString()}`);
  };

  return (
    <>
      <PageHeader
        eyebrow="Human oversight"
        title="Approval Review Queue"
        description="Review SupGent AI recommendations that need human judgment before customer-impacting work continues."
        onRefresh={() => {
          analyticsQuery.refetch();
          listQuery.refetch();
        }}
      />

      <section aria-labelledby="approval-command-title">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="approval-command-title" className="text-lg font-extrabold">Queue Health</h2>
            <p className="mt-1 text-sm text-muted">Safe operational metrics only. Evidence stays inside each review packet.</p>
          </div>
          {listQuery.dataUpdatedAt > 0 && (
            <p className="text-xs font-bold uppercase text-muted">Updated {formatDate(new Date(listQuery.dataUpdatedAt).toISOString())}</p>
          )}
        </div>
        {analyticsQuery.isLoading ? (
          <LoadingSkeleton />
        ) : analyticsQuery.isError ? (
          <ErrorState retry={() => analyticsQuery.refetch()} />
        ) : analyticsQuery.data ? (
          <MetricGrid>
            <MetricCard label="Waiting review" value={analyticsQuery.data.pending} tone={analyticsQuery.data.pending ? "warn" : "good"} detail={`Oldest wait ${formatDuration((analyticsQuery.data.oldest_pending_approval_age_seconds ?? 0) * 1000)}`} />
            <MetricCard label="Approved" value={analyticsQuery.data.approved} detail={`${formatPercent(analyticsQuery.data.approval_rate)} approval rate`} />
            <MetricCard label="Rejected" value={analyticsQuery.data.rejected} detail={`${formatPercent(analyticsQuery.data.rejection_rate)} rejection rate`} />
            <MetricCard label="Average review" value={formatDuration((analyticsQuery.data.average_review_time_seconds ?? 0) * 1000)} detail="Decision time after human pickup" />
          </MetricGrid>
        ) : null}
      </section>

      <section className="mt-8" aria-labelledby="approval-queue-title">
        <div className="mb-4">
          <h2 id="approval-queue-title" className="text-lg font-extrabold">Operational Reviews</h2>
          <p className="mt-1 text-sm text-muted">Each card explains what SupGent AI wants to do, why it paused, and where to decide.</p>
        </div>

        <div className="mb-5 space-y-3 rounded-3xl border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="grid gap-3 lg:grid-cols-[minmax(16rem,1fr)_repeat(3,minmax(9rem,auto))]">
            <SearchInput value={filters.search ?? ""} onChange={(value) => updateFilter("search", value)} placeholder="Search approval, ticket, customer, action, reason, or queue" />
            <SelectFilter label="Status" value={filters.status ?? ""} options={STATUS_OPTIONS} onChange={(value) => updateFilter("status", value)} />
            <SelectFilter label="Action" value={filters.action_type ?? ""} options={ACTION_OPTIONS} onChange={(value) => updateFilter("action_type", value)} />
            <SelectFilter label="Risk" value={filters.risk_level ?? ""} options={RISK_OPTIONS} onChange={(value) => updateFilter("risk_level", value)} />
          </div>
          <div className="grid gap-3 lg:grid-cols-[repeat(2,minmax(14rem,1fr))_repeat(2,minmax(9rem,auto))]">
            <label className="text-xs font-bold uppercase text-muted">Ticket<input className="field mt-1 h-10 min-h-0 text-sm normal-case" value={filters.ticket_id ?? ""} onChange={(event) => updateFilter("ticket_id", event.target.value)} placeholder="Ticket reference" /></label>
            <label className="text-xs font-bold uppercase text-muted">Workflow<input className="field mt-1 h-10 min-h-0 text-sm normal-case" value={filters.agent_run_id ?? ""} onChange={(event) => updateFilter("agent_run_id", event.target.value)} placeholder="Workflow reference" /></label>
            <SelectFilter label="Sort" value={filters.sort_by} options={SORT_OPTIONS} onChange={(value) => updateFilter("sort_by", value)} />
            <SelectFilter label="Order" value={filters.sort_order} options={ORDER_OPTIONS} onChange={(value) => updateFilter("sort_order", value)} />
          </div>
        </div>

        {listQuery.isLoading ? (
          <LoadingSkeleton rows={5} />
        ) : forbidden ? (
          <ErrorState title="Forbidden" detail="This account cannot access internal approval listings." />
        ) : listQuery.isError ? (
          <ErrorState retry={() => listQuery.refetch()} detail={isApiError(listQuery.error) && listQuery.error.status === 422 ? "One or more filters are invalid. Check UUID and enum values, then retry." : "The approval list endpoint did not return data."} />
        ) : listQuery.data && listQuery.data.items.length === 0 ? (
          <EmptyState title="No approvals match these filters" detail="Adjust the filters or clear the search to widen the result set." />
        ) : listQuery.data ? (
          <>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <ResultCount total={listQuery.data.total} page={listQuery.data.page} totalPages={listQuery.data.total_pages} />
              <PaginationControls page={listQuery.data.page} totalPages={listQuery.data.total_pages} pageSize={listQuery.data.page_size} onPageChange={(page) => updateFilter("page", page)} onPageSizeChange={(size) => updateFilter("page_size", size)} />
            </div>
            <div className="grid gap-4">
              {listQuery.data.items.map((approval) => (
                <article key={approval.id} className="panel p-5">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge value={approval.status} />
                        {approval.risk_level ? <StatusBadge value={approval.risk_level} /> : <span className="rounded-full bg-[var(--surface-2)] px-3 py-1 text-xs font-bold text-muted">Risk not scored</span>}
                        {approval.risk_level === "high" || approval.risk_level === "critical" ? <span className="rounded-full border border-amber-400 px-3 py-1 text-xs font-extrabold uppercase text-amber-700">Needs careful review</span> : null}
                      </div>
                      <h3 className="mt-3 text-xl font-extrabold">{approvalActionLabel(approval)}</h3>
                      <p className="mt-2 max-w-3xl text-sm leading-6 text-muted">
                        {approval.recommendation_summary ?? (approval.has_evidence ? "Evidence is available in the approval detail view." : "SupGent AI requested review without a summary.")}
                      </p>
                    </div>
                    <Link className="button-primary" href={`/dashboard/approvals/${approval.id}`}>
                      Review decision
                    </Link>
                  </div>
                  <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4">
                      <p className="text-xs font-bold uppercase text-muted">Customer context</p>
                      <p className="mt-1 font-bold">{approval.customer_name ?? "Customer not recorded"}</p>
                      <Link className="mt-1 block text-sm font-semibold text-[var(--accent)]" href={`/dashboard/tickets/${approval.ticket_id}`}>
                        {approval.ticket_number}
                      </Link>
                      <p className="mt-1 truncate text-xs text-muted">{approval.ticket_subject}</p>
                    </div>
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4">
                      <p className="text-xs font-bold uppercase text-muted">Why it paused</p>
                      <p className="mt-1 text-sm font-semibold">{riskCopy(approval.risk_level)}</p>
                      <p className="mt-2 text-xs text-muted">{approval.reason_codes?.length ? approval.reason_codes.map(humanize).join(", ") : "No reason codes recorded"}</p>
                    </div>
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4">
                      <p className="text-xs font-bold uppercase text-muted">Requested by</p>
                      <p className="mt-1 font-bold">{approval.requested_by_name ?? "SupGent AI"}</p>
                      <p className="mt-1 text-xs text-muted">{approval.queue_name ?? "No queue assigned"}</p>
                    </div>
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4">
                      <p className="text-xs font-bold uppercase text-muted">Waiting time</p>
                      <p className="mt-1 font-bold">{approval.review_duration_seconds == null ? formatDuration(approval.age_seconds * 1000) : formatDuration(approval.review_duration_seconds * 1000)}</p>
                      <p className="mt-1 text-xs text-muted">Requested {timeAgo(approval.created_at)}</p>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </>
        ) : null}
      </section>

      <div className="mt-6"><IdLookup label="Open approval by ID" placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" routeBase="/dashboard/approvals" /></div>
    </>
  );
}
