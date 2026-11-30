"use client";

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
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { formatDate, formatDuration, formatPercent, humanize, timeAgo } from "@/lib/utils";
import type {
  AIActivityFeed,
  AIOperationsOverview,
  ActionExecutionList,
  ActionExecutionListItem,
  ActionExecutionStatus,
} from "@/types/domain";

const STATUS_OPTIONS: { value: ActionExecutionStatus; label: string }[] = [
  { value: "planned", label: "Planned" },
  { value: "running", label: "Running" },
  { value: "waiting_approval", label: "Waiting for approval" },
  { value: "waiting_human", label: "Waiting for human" },
  { value: "completed", label: "Completed" },
  { value: "failed", label: "Failed" },
  { value: "blocked", label: "Policy blocked" },
  { value: "cancelled", label: "Cancelled" },
];

type ExecutionFilters = {
  page: number;
  page_size: number;
  search?: string;
  status?: ActionExecutionStatus;
  action_type?: string;
  tool_name?: string;
  ticket_id?: string;
  agent_run_id?: string;
};

function readFilters(searchParams: URLSearchParams): ExecutionFilters {
  const status = searchParams.get("status");
  return {
    page: Number(searchParams.get("page") ?? "1") || 1,
    page_size: Number(searchParams.get("page_size") ?? "25") || 25,
    search: searchParams.get("search") ?? undefined,
    status: STATUS_OPTIONS.some((option) => option.value === status) ? (status as ActionExecutionStatus) : undefined,
    action_type: searchParams.get("action_type") ?? undefined,
    tool_name: searchParams.get("tool_name") ?? undefined,
    ticket_id: searchParams.get("ticket_id") ?? undefined,
    agent_run_id: searchParams.get("agent_run_id") ?? undefined,
  };
}

function executionStatusLabel(status: string) {
  if (status === "waiting_approval") return "Waiting for approval";
  if (status === "waiting_human") return "Waiting for human";
  if (status === "blocked") return "Policy blocked";
  return humanize(status);
}

function executionDuration(execution: ActionExecutionListItem) {
  const started = execution.started_at ? new Date(execution.started_at).getTime() : null;
  const completed = execution.completed_at ? new Date(execution.completed_at).getTime() : null;
  if (!started || !completed || Number.isNaN(started) || Number.isNaN(completed)) return "In progress";
  return formatDuration(Math.max(completed - started, 0));
}

function ownershipLabel(execution: ActionExecutionListItem) {
  if (execution.status === "waiting_approval") return "Human approval required";
  if (execution.handoff_required) return "Human handoff required";
  if (execution.requires_approval) return "Approval gated";
  return "AI-owned workflow";
}

function visibleExecutions(items: ActionExecutionListItem[], search?: string) {
  if (!search) return items;
  const needle = search.toLowerCase();
  return items.filter((item) =>
    [
      item.action_type,
      item.tool_name,
      item.safe_summary,
      item.status,
      item.ticket_id,
      item.conversation_id,
      item.approval_request_id,
    ]
      .filter(Boolean)
      .some((value) => String(value).toLowerCase().includes(needle)),
  );
}

export default function AgentRunsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const filters = readFilters(searchParams);

  const updateFilter = (key: keyof ExecutionFilters, value: string | number) => {
    const next = new URLSearchParams(searchParams.toString());
    if (value === "") next.delete(key);
    else next.set(key, String(value));
    if (key !== "page") next.set("page", "1");
    router.replace(`/dashboard/agent-runs?${next.toString()}`);
  };

  const executionQuery = useQuery({
    queryKey: ["ai-executions", filters],
    queryFn: () =>
      apiRequest<ActionExecutionList>("/ai/executions", {
        query: {
          page: filters.page,
          page_size: filters.page_size,
          status: filters.status,
          action_type: filters.action_type,
          tool_name: filters.tool_name,
          ticket_id: filters.ticket_id,
          agent_run_id: filters.agent_run_id,
        },
      }),
    placeholderData: keepPreviousData,
    retry: 1,
    staleTime: 15_000,
  });
  const overviewQuery = useQuery({
    queryKey: ["analytics", "ai-operations"],
    queryFn: () => apiRequest<AIOperationsOverview>("/analytics/ai-operations"),
    retry: 1,
    staleTime: 30_000,
  });
  const activityQuery = useQuery({
    queryKey: ["ai-activity", "operations"],
    queryFn: () => apiRequest<AIActivityFeed>("/ai/activity", { query: { limit: 5 } }),
    retry: 1,
    staleTime: 20_000,
  });

  const forbidden = executionQuery.error && isApiError(executionQuery.error) && executionQuery.error.status === 403;
  const items = visibleExecutions(executionQuery.data?.items ?? [], filters.search);

  return (
    <>
      <PageHeader
        eyebrow="AI Operations"
        title="AI Operations"
        description="Monitor AI action executions, approval gates, handoffs, and policy blocks without exposing prompts or internal reasoning."
        onRefresh={() => {
          executionQuery.refetch();
          overviewQuery.refetch();
          activityQuery.refetch();
        }}
      />

      <section aria-labelledby="ai-operations-summary">
        <h2 id="ai-operations-summary" className="mb-3 text-lg font-extrabold">Operations Pulse</h2>
        {overviewQuery.isLoading ? (
          <LoadingSkeleton />
        ) : overviewQuery.isError ? (
          <ErrorState retry={() => overviewQuery.refetch()} detail="AI operations metrics could not be loaded." />
        ) : overviewQuery.data ? (
          <MetricGrid>
            <MetricCard label="AI handling now" value={overviewQuery.data.ai_handling_now} detail={`${overviewQuery.data.human_handling_now} with humans`} />
            <MetricCard label="Waiting approval" value={overviewQuery.data.waiting_approval} tone={overviewQuery.data.waiting_approval ? "warn" : "good"} detail={`${overviewQuery.data.handoff_pending} handoff pending`} />
            <MetricCard label="Policy blocked" value={overviewQuery.data.policy_blocked} tone={overviewQuery.data.policy_blocked ? "warn" : "good"} detail="Blocked by policy, not a system crash" />
            <MetricCard label="Handoff rate" value={formatPercent(overviewQuery.data.handoff_rate)} detail={`${overviewQuery.data.human_handoffs} human handoffs`} />
          </MetricGrid>
        ) : null}
      </section>

      <section className="mt-8" aria-labelledby="execution-list-title">
        <div className="mb-4">
          <h2 id="execution-list-title" className="text-lg font-extrabold">Execution Queue</h2>
          <p className="mt-1 text-sm text-muted">Safe execution summaries from <code>/ai/executions</code>. Raw prompts, tool arguments, SQL, and traces stay hidden.</p>
        </div>

        <div className="mb-5 space-y-3 rounded-3xl border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="grid gap-3 lg:grid-cols-[minmax(16rem,1fr)_repeat(3,minmax(9rem,auto))]">
            <SearchInput value={filters.search ?? ""} onChange={(value) => updateFilter("search", value)} placeholder="Search action, safe summary, status, ticket, or conversation" />
            <SelectFilter label="Status" value={filters.status ?? ""} options={STATUS_OPTIONS} onChange={(value) => updateFilter("status", value as ActionExecutionStatus)} />
            <label className="text-xs font-bold uppercase text-muted">Action<input className="field mt-1 h-10 min-h-0 text-sm normal-case" value={filters.action_type ?? ""} onChange={(event) => updateFilter("action_type", event.target.value)} placeholder="refund, handoff..." /></label>
            <label className="text-xs font-bold uppercase text-muted">Source<input className="field mt-1 h-10 min-h-0 text-sm normal-case" value={filters.tool_name ?? ""} onChange={(event) => updateFilter("tool_name", event.target.value)} placeholder="Action source" /></label>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <label className="text-xs font-bold uppercase text-muted">Ticket<input className="field mt-1 h-10 min-h-0 text-sm normal-case" value={filters.ticket_id ?? ""} onChange={(event) => updateFilter("ticket_id", event.target.value)} placeholder="Ticket reference" /></label>
            <label className="text-xs font-bold uppercase text-muted">Workflow<input className="field mt-1 h-10 min-h-0 text-sm normal-case" value={filters.agent_run_id ?? ""} onChange={(event) => updateFilter("agent_run_id", event.target.value)} placeholder="Workflow reference" /></label>
          </div>
        </div>

        {executionQuery.isLoading ? (
          <LoadingSkeleton rows={5} />
        ) : forbidden ? (
          <ErrorState title="Forbidden" detail="This account cannot access internal AI operations." />
        ) : executionQuery.isError ? (
          <ErrorState retry={() => executionQuery.refetch()} detail="The AI execution endpoint did not return data." />
        ) : executionQuery.data && items.length === 0 ? (
          <EmptyState title="No AI operations match these filters" detail="Adjust filters or clear search to widen the result set." />
        ) : executionQuery.data ? (
          <>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <ResultCount total={executionQuery.data.total} page={executionQuery.data.page} totalPages={Math.ceil(executionQuery.data.total / executionQuery.data.page_size)} />
              <PaginationControls page={executionQuery.data.page} totalPages={Math.ceil(executionQuery.data.total / executionQuery.data.page_size)} pageSize={executionQuery.data.page_size} onPageChange={(page) => updateFilter("page", page)} onPageSizeChange={(size) => updateFilter("page_size", size)} />
            </div>
            <div className="grid gap-4">
              {items.map((execution) => (
                <article key={execution.id} className="panel p-5">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge value={executionStatusLabel(execution.status)} />
                        {execution.status === "blocked" ? <span className="rounded-full border border-amber-400 px-3 py-1 text-xs font-extrabold uppercase text-amber-700">Policy protected</span> : null}
                        {execution.requires_approval ? <span className="rounded-full bg-[var(--surface-2)] px-3 py-1 text-xs font-bold">Approval gated</span> : null}
                      </div>
                      <h3 className="mt-3 text-xl font-extrabold">{humanize(execution.action_type)}</h3>
                      <p className="mt-2 max-w-3xl text-sm leading-6 text-muted">
                        {execution.safe_summary ?? "No safe summary was recorded for this execution."}
                      </p>
                    </div>
                    <Link className="button-primary" href={`/dashboard/agent-runs/${execution.id}`}>
                      Open operation
                    </Link>
                  </div>
                  <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4">
                      <p className="text-xs font-bold uppercase text-muted">Customer or ticket context</p>
                      {execution.ticket_id ? (
                        <Link className="mt-1 block font-bold text-[var(--accent)]" href={`/dashboard/tickets/${execution.ticket_id}`}>
                          Ticket-linked workflow
                        </Link>
                      ) : (
                        <p className="mt-1 font-bold">No ticket link</p>
                      )}
                      <p className="mt-1 text-xs text-muted">{execution.conversation_id ? "Conversation context available" : "Conversation not recorded"}</p>
                    </div>
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4">
                      <p className="text-xs font-bold uppercase text-muted">Ownership</p>
                      <p className="mt-1 font-bold">{ownershipLabel(execution)}</p>
                      <p className="mt-1 text-xs text-muted">{execution.handoff_reason ? humanize(execution.handoff_reason) : "No handoff reason recorded"}</p>
                    </div>
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4">
                      <p className="text-xs font-bold uppercase text-muted">Timing</p>
                      <p className="mt-1 font-bold">{executionDuration(execution)}</p>
                      <p className="mt-1 text-xs text-muted">Started {execution.started_at ? timeAgo(execution.started_at) : "not yet"}</p>
                    </div>
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4">
                      <p className="text-xs font-bold uppercase text-muted">Approval state</p>
                      <p className="mt-1 font-bold">{execution.approval_request_id ? "Approval requested" : execution.requires_approval ? "Approval required" : "No approval needed"}</p>
                      {execution.approval_request_id && (
                        <Link className="mt-1 block text-xs font-bold text-[var(--accent)]" href={`/dashboard/approvals/${execution.approval_request_id}`}>
                          Open approval
                        </Link>
                      )}
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </>
        ) : null}
      </section>

      <section className="mt-8" aria-labelledby="safe-activity-title">
        <h2 id="safe-activity-title" className="text-lg font-extrabold">Recent Safe Activity</h2>
        <div className="mt-3 grid gap-3">
          {activityQuery.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : activityQuery.isError ? (
            <ErrorState retry={() => activityQuery.refetch()} detail="Recent AI activity could not be loaded." />
          ) : activityQuery.data?.items.length ? (
            activityQuery.data.items.map((item) => (
              <div key={`${item.occurred_at}-${item.event}-${item.execution_id ?? item.ticket_id ?? item.label}`} className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-bold">{item.label}</p>
                  <StatusBadge value={executionStatusLabel(item.status)} />
                </div>
                <p className="mt-1 text-xs text-muted">{humanize(item.event)} · {formatDate(item.occurred_at)}</p>
              </div>
            ))
          ) : (
            <EmptyState title="No recent AI activity" detail="Safe activity labels will appear here once executions emit events." />
          )}
        </div>
      </section>

      <div className="mt-6">
        <IdLookup label="Open operation by ID" placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" routeBase="/dashboard/agent-runs" validationMessage="Enter a valid operation ID." />
      </div>
    </>
  );
}
