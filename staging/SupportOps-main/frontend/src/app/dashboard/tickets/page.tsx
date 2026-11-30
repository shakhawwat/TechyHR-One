"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  CircleDot,
  Clock3,
  Inbox,
  MessageSquare,
  RefreshCw,
  ShieldAlert,
  UserCheck,
  UserRound,
  Users,
} from "lucide-react";
import { IdLookup } from "@/components/ui/id-lookup";
import { PaginationControls, ResultCount, SelectFilter } from "@/components/ui/list-controls";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { StatusBadge, PriorityBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { getDashboardRoleMode, isOperationalExecutionMode } from "@/lib/presentation/role-ia";
import { humanize, timeAgo } from "@/lib/utils";
import type { InboxItem, InboxListResponse } from "@/types/domain";
import { useAuth } from "@/providers/auth-provider";

type InboxFilters = {
  page: number;
  page_size: number;
  view?: string;
  assigned_to_me?: boolean;
  unassigned?: boolean;
  owner_type?: "ai" | "human" | "unassigned";
  runtime_state?: string;
  waiting_approval?: boolean;
  handoff_pending?: boolean;
  waiting_customer?: boolean;
  sla_risk?: boolean;
  queue_id?: string;
  channel_id?: string;
  priority?: string;
  status?: string;
};

type QuickFilter = {
  key: string;
  label: string;
  description: string;
  query: Partial<InboxFilters>;
};

const QUICK_FILTERS: QuickFilter[] = [
  { key: "all", label: "All", description: "Every active conversation", query: {} },
  { key: "assigned_to_me", label: "Assigned to me", description: "Owned work for this agent", query: { assigned_to_me: true } },
  { key: "unassigned", label: "Unassigned", description: "Needs an owner", query: { unassigned: true } },
  { key: "ai", label: "AI handling", description: "SupGent AI currently owns it", query: { owner_type: "ai" } },
  { key: "human", label: "Human handling", description: "A teammate currently owns it", query: { owner_type: "human" } },
  { key: "approval", label: "Waiting approval", description: "Supervisor decision required", query: { waiting_approval: true } },
  { key: "handoff", label: "Handoff", description: "AI is asking for a human", query: { handoff_pending: true } },
  { key: "waiting_customer", label: "Waiting customer", description: "Customer has the next move", query: { waiting_customer: true } },
  { key: "sla_risk", label: "SLA risk", description: "Warning or breach", query: { sla_risk: true } },
];

const PRIORITY_OPTIONS = ["low", "normal", "high", "urgent"].map((value) => ({ value, label: humanize(value) }));
const STATUS_OPTIONS = [
  "open",
  "triaged",
  "assigned",
  "in_progress",
  "waiting_for_customer",
  "waiting_for_approval",
  "resolved",
  "closed",
].map((value) => ({ value, label: humanize(value) }));
const PAGE_SIZE_OPTIONS = [
  { value: "15", label: "15 rows" },
  { value: "25", label: "25 rows" },
  { value: "50", label: "50 rows" },
];

function readBool(searchParams: URLSearchParams, key: string) {
  const value = searchParams.get(key);
  if (value === null) return undefined;
  return value === "true";
}

function readFilters(searchParams: URLSearchParams): InboxFilters {
  return {
    page: Number(searchParams.get("page") ?? "1") || 1,
    page_size: Number(searchParams.get("page_size") ?? "25") || 25,
    view: searchParams.get("view") ?? "all",
    assigned_to_me: readBool(searchParams, "assigned_to_me"),
    unassigned: readBool(searchParams, "unassigned"),
    owner_type: (searchParams.get("owner_type") as InboxFilters["owner_type"]) ?? undefined,
    runtime_state: searchParams.get("runtime_state") ?? undefined,
    waiting_approval: readBool(searchParams, "waiting_approval"),
    handoff_pending: readBool(searchParams, "handoff_pending"),
    waiting_customer: readBool(searchParams, "waiting_customer"),
    sla_risk: readBool(searchParams, "sla_risk"),
    queue_id: searchParams.get("queue_id") ?? undefined,
    channel_id: searchParams.get("channel_id") ?? undefined,
    priority: searchParams.get("priority") ?? undefined,
    status: searchParams.get("status") ?? undefined,
  };
}

function queryFromFilters(filters: InboxFilters) {
  return {
    page: filters.page,
    page_size: filters.page_size,
    assigned_to_me: filters.assigned_to_me,
    unassigned: filters.unassigned,
    owner_type: filters.owner_type,
    runtime_state: filters.runtime_state,
    waiting_approval: filters.waiting_approval,
    handoff_pending: filters.handoff_pending,
    waiting_customer: filters.waiting_customer,
    sla_risk: filters.sla_risk,
    queue_id: filters.queue_id,
    channel_id: filters.channel_id,
    priority: filters.priority,
    status: filters.status,
  };
}

function ownerLabel(item: InboxItem) {
  if (item.owner_type === "ai") return "SupGent AI";
  if (item.owner_type === "human") return item.assigned_agent_name ?? "Human";
  return "Unassigned";
}

function runtimeLabel(value: string) {
  const labels: Record<string, string> = {
    active: "Active",
    ai_working: "AI handling",
    human_working: "Human handling",
    waiting_customer: "Waiting for customer",
    waiting_approval: "Waiting for approval",
    handoff_pending: "Handoff pending",
    resolved: "Resolved",
  };
  return labels[value] ?? humanize(value);
}

function runtimeTone(value: string) {
  if (value === "ai_working") return "border-violet-200 bg-violet-50 text-violet-700 dark:border-violet-400/20 dark:bg-violet-500/10 dark:text-violet-200";
  if (value === "human_working") return "border-blue-200 bg-blue-50 text-blue-700 dark:border-blue-400/20 dark:bg-blue-500/10 dark:text-blue-200";
  if (value === "waiting_approval" || value === "handoff_pending") return "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-400/20 dark:bg-amber-500/10 dark:text-amber-200";
  if (value === "waiting_customer") return "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-400/20 dark:bg-sky-500/10 dark:text-sky-200";
  if (value === "resolved") return "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-400/20 dark:bg-emerald-500/10 dark:text-emerald-200";
  return "border-[var(--border)] bg-[var(--surface-2)] text-[var(--fg-primary)]";
}

function OwnerBadge({ item }: { item: InboxItem }) {
  const Icon = item.owner_type === "ai" ? Bot : item.owner_type === "human" ? UserRound : CircleDot;
  const tone =
    item.owner_type === "ai"
      ? "border-violet-200 bg-violet-50 text-violet-700"
      : item.owner_type === "human"
        ? "border-blue-200 bg-blue-50 text-blue-700"
        : "border-border bg-surface-secondary text-text-secondary";
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-bold ${tone}`}>
      <Icon size={13} />
      {ownerLabel(item)}
    </span>
  );
}

function SignalPills({ item }: { item: InboxItem }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {item.waiting_approval ? (
        <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-bold text-amber-700">
          <ShieldAlert size={12} /> Approval
        </span>
      ) : null}
      {item.handoff_state ? (
        <span className="inline-flex items-center gap-1 rounded-full border border-orange-200 bg-orange-50 px-2 py-0.5 text-[11px] font-bold text-orange-700">
          <Users size={12} /> {humanize(item.handoff_state)}
        </span>
      ) : null}
      {item.sla_status && item.sla_status !== "healthy" && item.sla_status !== "not_tracked" ? (
        <span className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] font-bold text-rose-700">
          <AlertTriangle size={12} /> {humanize(item.sla_status)}
        </span>
      ) : null}
      {item.unread ? (
        <span className="inline-flex items-center gap-1 rounded-full border border-[var(--accent)] bg-violet-50 px-2 py-0.5 text-[11px] font-bold text-[var(--accent)]">
          <MessageSquare size={12} /> Unread
        </span>
      ) : null}
    </div>
  );
}

function InboxRow({ item, adminMode }: { item: InboxItem; adminMode: boolean }) {
  const customer = item.customer_name ?? item.customer_email ?? "Unknown customer";
  const href = `/dashboard/tickets/${item.ticket_id}/workspace?conversation_id=${item.conversation_id}`;
  return (
    <Link
      href={href}
      className="interactive-strong group grid gap-4 border-b border-[var(--border)] px-4 py-4 last:border-b-0 hover:bg-[var(--surface-2)] lg:grid-cols-[minmax(0,1fr)_15rem_10rem]"
    >
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold text-[var(--fg-primary)]">{customer}</span>
          <span className="font-mono text-[11px] font-bold uppercase tracking-wide text-muted">{item.ticket_number}</span>
          <span className={`rounded-full border px-2 py-0.5 text-[11px] font-bold ${runtimeTone(item.runtime_state)}`}>
            {runtimeLabel(item.runtime_state)}
          </span>
        </div>
        <p className="mt-2 line-clamp-2 text-sm leading-6 text-[var(--fg-primary)]">
          {item.latest_message_preview ?? "No customer-visible message yet."}
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-muted">
          <span>{item.queue_name ?? "No queue"}</span>
          <span aria-hidden="true">·</span>
          <span>{humanize(item.channel || item.support_channel_name || "unknown channel")}</span>
          {item.ai_activity_state ? (
            <>
              <span aria-hidden="true">·</span>
              <span className="inline-flex items-center gap-1 text-violet-700">
                <Bot size={12} /> {humanize(item.ai_activity_state)}
              </span>
            </>
          ) : null}
        </div>
      </div>
      <div className="space-y-2">
        <OwnerBadge item={item} />
        <SignalPills item={item} />
      </div>
      <div className="flex flex-col items-start gap-2 lg:items-end">
        <PriorityBadge value={item.priority} />
        <StatusBadge value={item.status} />
        <span className="inline-flex items-center gap-1 text-xs text-muted">
          <Clock3 size={12} />
          {item.latest_message_timestamp ? timeAgo(item.latest_message_timestamp) : timeAgo(item.updated_at)}
        </span>
        <span className="text-xs font-bold text-[var(--accent)] group-hover:underline">
          {adminMode ? "Inspect conversation" : "Open workspace"}
        </span>
      </div>
    </Link>
  );
}

function InboxSkeleton() {
  return (
    <div className="panel overflow-hidden">
      {Array.from({ length: 5 }).map((_, index) => (
        <div key={index} className="grid gap-4 border-b border-[var(--border)] px-4 py-4 last:border-b-0 lg:grid-cols-[minmax(0,1fr)_15rem_10rem]">
          <div>
            <div className="h-4 w-48 animate-pulse rounded bg-[var(--surface-2)]" />
            <div className="mt-3 h-3 w-full animate-pulse rounded bg-[var(--surface-2)]" />
            <div className="mt-2 h-3 w-2/3 animate-pulse rounded bg-[var(--surface-2)]" />
          </div>
          <div className="h-8 w-32 animate-pulse rounded-full bg-[var(--surface-2)]" />
          <div className="h-8 w-24 animate-pulse rounded-full bg-[var(--surface-2)] lg:justify-self-end" />
        </div>
      ))}
    </div>
  );
}

export default function TicketsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const filters = readFilters(searchParams);
  const { user, status, token, role } = useAuth();
  const roleMode = getDashboardRoleMode(role ?? user?.role);
  const isAgent = roleMode === "support_agent";
  const isAdmin = roleMode === "administrator";
  const showOperationalSummary = isOperationalExecutionMode(roleMode);

  const updateParams = (updates: Partial<Record<keyof InboxFilters, string | number | boolean | undefined>>) => {
    const next = new URLSearchParams(searchParams.toString());
    Object.entries(updates).forEach(([key, value]) => {
      if (value === undefined || value === "") next.delete(key);
      else next.set(key, String(value));
    });
    if (!("page" in updates)) next.set("page", "1");
    const qs = next.toString();
    router.replace(qs ? `/dashboard/tickets?${qs}` : "/dashboard/tickets");
  };

  const applyQuickFilter = (quick: QuickFilter) => {
    const next: Partial<Record<keyof InboxFilters, string | number | boolean | undefined>> = {
      view: quick.key,
      assigned_to_me: undefined,
      unassigned: undefined,
      owner_type: undefined,
      runtime_state: undefined,
      waiting_approval: undefined,
      handoff_pending: undefined,
      waiting_customer: undefined,
      sla_risk: undefined,
      ...quick.query,
    };
    updateParams(next);
  };

  const queryPayload = useMemo(() => queryFromFilters(filters), [filters]);
  const query = useQuery({
    queryKey: ["dashboard", "inbox", queryPayload],
    queryFn: () => apiRequest<InboxListResponse>("/dashboard/inbox", { query: queryPayload }),
    enabled: status === "authenticated" && Boolean(token) && Boolean(user) && (role ?? user?.role) !== "customer",
    placeholderData: keepPreviousData,
    retry: false,
    staleTime: 15_000,
  });

  const forbidden = query.error && isApiError(query.error) && query.error.status === 403;
  const items = useMemo(() => query.data?.items ?? [], [query.data?.items]);
  const activeQuick = filters.view ?? "all";
  const noticeParam = searchParams.get("notice");
  const noticeMap: Record<string, string> = {
    employee_access_restricted: "Employee management is available to supervisors and administrators.",
    queue_access_restricted: "Queue management is available to supervisors and administrators.",
    workforce_access_restricted: "Workforce capacity is available to supervisors and administrators.",
    approval_access_restricted: "Approval operations are available to supervisors and administrators.",
    sla_access_restricted: "SLA monitoring is available to supervisors and administrators.",
    safety_access_restricted: "Safety policy management is available to supervisors and administrators.",
  };
  const noticeMessage = noticeParam ? noticeMap[noticeParam] : null;
  const hasActiveFilters = activeQuick !== "all" || Boolean(filters.priority || filters.status || filters.channel_id || filters.queue_id);
  const metrics = useMemo(() => ({
    total: query.data?.total ?? 0,
    aiOwned: items.filter((item) => item.owner_type === "ai").length,
    humanOwned: items.filter((item) => item.owner_type === "human").length,
    attention: items.filter((item) => item.waiting_approval || item.handoff_state || (item.sla_status && !["healthy", "not_tracked"].includes(item.sla_status))).length,
  }), [items, query.data?.total]);
  const queueOptions = useMemo(() => {
    const options = new Map<string, string>();
    items.forEach((item) => {
      if (item.queue_id) options.set(item.queue_id, item.queue_name ?? item.queue_id);
    });
    return Array.from(options, ([value, label]) => ({ value, label }));
  }, [items]);
  const channelOptions = useMemo(() => {
    const options = new Map<string, string>();
    items.forEach((item) => {
      if (item.support_channel_id) {
        options.set(item.support_channel_id, item.support_channel_name ?? humanize(item.channel));
      }
    });
    return Array.from(options, ([value, label]) => ({ value, label }));
  }, [items]);

  const clearNotice = () => {
    const next = new URLSearchParams(searchParams.toString());
    next.delete("notice");
    const qs = next.toString();
    router.replace(qs ? `/dashboard/tickets?${qs}` : "/dashboard/tickets");
  };
  const clearFilters = () => router.replace("/dashboard/tickets");

  return (
    <>
      <section className="panel mb-5 p-4 sm:p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="mb-1.5 inline-flex items-center gap-2 rounded-full border border-violet-200 bg-[#F3E8FF] px-3 py-1 text-xs font-bold uppercase tracking-wider text-[var(--accent)] dark:border-violet-300/15 dark:bg-violet-500/10">
              <Inbox size={14} /> Conversations
            </div>
            <h1 className="text-2xl font-extrabold tracking-tight text-[var(--fg-primary)]">
              {isAgent ? "Inbox" : isAdmin ? "Ticket Inspection" : "Team Inbox"}
            </h1>
            <p className="mt-1 max-w-2xl text-sm leading-6 text-muted">
              See customer conversations across SupGent AI and your support team, with handoffs, approvals, and urgent work in one place.
            </p>
          </div>
          <button type="button" className="button-secondary inline-flex items-center gap-2 self-start" onClick={() => query.refetch()}>
            <RefreshCw size={15} /> Refresh
          </button>
        </div>
      </section>

      {noticeMessage && (
        <div className="mb-4 flex items-center justify-between rounded-xl border border-amber-500/20 bg-amber-500/10 p-3 text-xs font-medium text-amber-800" data-testid="restricted-notice-banner">
          <span>{noticeMessage}</span>
          <button type="button" onClick={clearNotice} className="px-1.5 text-sm font-bold text-muted hover:text-foreground">x</button>
        </div>
      )}

      {query.data && showOperationalSummary ? (
        <section className="mb-5 grid gap-3 md:grid-cols-4">
          {[
            { label: "Conversations", value: metrics.total, icon: MessageSquare },
            { label: "SupGent AI", value: metrics.aiOwned, icon: Bot },
            { label: "Human owned", value: metrics.humanOwned, icon: UserCheck },
            { label: "Needs attention", value: metrics.attention, icon: AlertTriangle },
          ].map((metric) => (
            <div key={metric.label} className="panel flex items-center justify-between p-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-muted">{metric.label}</p>
                <p className="mt-1 text-2xl font-extrabold">{metric.value}</p>
              </div>
              <metric.icon className="text-[var(--accent)]" size={22} />
            </div>
          ))}
        </section>
      ) : null}

      <section className="mb-5 space-y-3">
        <div className="flex gap-2 overflow-x-auto pb-1">
          {QUICK_FILTERS.map((quick) => {
            const active = activeQuick === quick.key;
            return (
              <button
                key={quick.key}
                type="button"
                onClick={() => applyQuickFilter(quick)}
                title={quick.description}
                className={`interactive-nav min-w-fit rounded-xl border px-3 py-2 text-left ${
                  active
                    ? "border-[var(--accent)] bg-[#F3E8FF] text-[var(--accent)] dark:bg-violet-500/10"
                    : "border-[var(--border)] bg-surface text-[var(--fg-primary)] hover:bg-surface-secondary"
                }`}
              >
                <span className="block text-xs font-extrabold">{quick.label}</span>
              </button>
            );
          })}
        </div>
        <details className="rounded-[14px] border border-[var(--border)] bg-[var(--surface)] p-3 shadow-[var(--shadow-xs)]">
          <summary className="cursor-pointer text-xs font-extrabold uppercase tracking-wider text-muted">
            Filters
          </summary>
          <div className="mt-3 grid gap-3 lg:grid-cols-5">
            <SelectFilter label="Queue" value={filters.queue_id ?? ""} options={queueOptions} onChange={(value) => updateParams({ queue_id: value || undefined })} />
            <SelectFilter label="Support channel" value={filters.channel_id ?? ""} options={channelOptions} onChange={(value) => updateParams({ channel_id: value || undefined })} />
            <SelectFilter label="Priority" value={filters.priority ?? ""} options={PRIORITY_OPTIONS} onChange={(value) => updateParams({ priority: value || undefined })} />
            <SelectFilter label="Status" value={filters.status ?? ""} options={STATUS_OPTIONS} onChange={(value) => updateParams({ status: value || undefined })} />
            <SelectFilter label="Page size" value={String(filters.page_size)} options={PAGE_SIZE_OPTIONS} onChange={(value) => updateParams({ page_size: Number(value) })} />
          </div>
        </details>
      </section>

      {query.isLoading ? (
        <InboxSkeleton />
      ) : forbidden ? (
        <ErrorState title="Forbidden" detail="This account cannot access staff-wide inbox operations." />
      ) : query.isError ? (
        <ErrorState retry={() => query.refetch()} detail="The dashboard inbox endpoint did not return data." />
      ) : items.length === 0 ? (
        <EmptyState
          title={hasActiveFilters ? "No conversations match these filters." : "You're all caught up"}
          detail={
            hasActiveFilters
              ? "Clear or adjust filters to widen the inbox."
              : "No customer conversations need your attention right now. New conversations will appear here automatically."
          }
          action={
            hasActiveFilters ? (
              <button type="button" className="button-secondary" onClick={clearFilters}>
                Clear filters
              </button>
            ) : undefined
          }
        />
      ) : query.data ? (
        <>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <ResultCount total={query.data.total} page={query.data.page} totalPages={query.data.total_pages} />
            <PaginationControls
              page={query.data.page}
              totalPages={query.data.total_pages}
              pageSize={query.data.page_size}
              onPageChange={(page) => updateParams({ page })}
              onPageSizeChange={(size) => updateParams({ page_size: size })}
            />
          </div>
          <div className="panel overflow-hidden">
            <div className="border-b border-[var(--border)] bg-[var(--surface-2)] px-4 py-3 text-xs font-bold uppercase tracking-wider text-muted">
              Conversation queue
            </div>
            {items.map((item) => (
              <InboxRow key={`${item.conversation_id}:${item.ticket_id}`} item={item} adminMode={isAdmin} />
            ))}
          </div>
        </>
      ) : null}

      {roleMode === "administrator" && (
        <div className="mt-6">
          <IdLookup label="Open ticket by ID" placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" routeBase="/dashboard/tickets" />
        </div>
      )}

      <div className="sr-only" aria-live="polite">
        <CheckCircle2 size={1} /> Inbox data is loaded from GET /dashboard/inbox.
      </div>
    </>
  );
}
