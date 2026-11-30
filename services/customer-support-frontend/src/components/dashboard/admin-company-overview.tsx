"use client";

import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Clock3,
  Gauge,
  Radio,
  ShieldCheck,
  Users,
} from "lucide-react";

import { CommandCenterPriorityWork } from "@/components/dashboard/command-center-priority-work";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorState } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { useCommandCenter } from "@/hooks/use-command-center";
import { formatPercent, humanize, timeAgo } from "@/lib/utils";
import type {
  CommandCenter,
  DashboardActivity,
  DashboardAttentionItem,
  DashboardQueue,
} from "@/types/domain";

function formatNumber(value: number | null | undefined) {
  return (value ?? 0).toLocaleString();
}

function actionHref(actionKey: string) {
  const routes: Record<string, string> = {
    open_approvals: "/dashboard/approvals",
    open_sla_risks: "/dashboard/sla",
    open_handoffs: "/dashboard/tickets?handoff_pending=true",
    open_ai_failures: "/dashboard/agent-runs",
    open_channels: "/dashboard/settings",
    open_knowledge: "/dashboard/memory",
    open_ai_settings: "/dashboard/settings",
    open_billing: "/dashboard/settings",
  };
  return routes[actionKey] ?? "/dashboard/tickets";
}

function attentionTone(severity: string) {
  if (severity === "high") return "border-red-500/20 bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-300";
  if (severity === "medium") return "border-amber-500/20 bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300";
  return "border-border bg-surface-secondary text-text-secondary";
}

function CommandCenterSkeleton() {
  return (
    <>
      <PageHeader title="Command Center" description="Loading your live AI operations snapshot." />
      <div className="space-y-4" aria-label="Loading command center">
        <div className="grid gap-3 xl:grid-cols-5">
          {Array.from({ length: 5 }).map((_, index) => (
            <div key={index} className="h-24 animate-pulse rounded-2xl bg-surface shadow-[var(--shadow-xs)]" />
          ))}
        </div>
        <div className="grid gap-4 xl:grid-cols-[1.15fr_.85fr]">
          <div className="h-64 animate-pulse rounded-[20px] bg-surface shadow-[var(--shadow-xs)]" />
          <div className="h-64 animate-pulse rounded-[20px] bg-surface shadow-[var(--shadow-xs)]" />
        </div>
        <div className="grid gap-4 xl:grid-cols-[1fr_.9fr]">
          <div className="h-72 animate-pulse rounded-[20px] bg-surface shadow-[var(--shadow-xs)]" />
          <div className="h-72 animate-pulse rounded-[20px] bg-surface shadow-[var(--shadow-xs)]" />
        </div>
      </div>
    </>
  );
}

function WorkspaceContext({ workspace }: { workspace: CommandCenter["workspace"] }) {
  const trialLabel =
    workspace.trial_days_remaining !== null && workspace.trial_days_remaining !== undefined
      ? `${workspace.trial_days_remaining} days remaining`
      : null;

  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
      <span className="font-semibold text-foreground">{workspace.name}</span>
      {workspace.plan ? <StatusBadge>{humanize(workspace.plan)}</StatusBadge> : null}
      {workspace.subscription_status ? <StatusBadge variant="gray">{humanize(workspace.subscription_status)}</StatusBadge> : null}
      {trialLabel ? <span className="rounded-full bg-accent-soft px-3 py-1 font-bold text-accent">Trial · {trialLabel}</span> : null}
      <span className="rounded-full bg-surface-2 px-3 py-1 font-semibold">
        {workspace.launched ? "Launched" : "Not launched"}
      </span>
      {!workspace.launched ? (
        <span className="rounded-full bg-amber-50 px-3 py-1 font-semibold text-amber-700 dark:bg-amber-500/10 dark:text-amber-300">
          Workspace setup still in progress
        </span>
      ) : null}
      {workspace.ai_enabled ? (
        <span className="rounded-full bg-emerald-50 px-3 py-1 font-semibold text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">
          AI enabled
        </span>
      ) : null}
    </div>
  );
}

function AdminHero({ data, onRefresh }: { data: CommandCenter; onRefresh: () => void }) {
  const ops = data.operations;
  const attentionTotal =
    (data.attention ?? []).reduce((total, item) => total + item.count, 0) ||
    ops.waiting_approval + ops.handoff_pending + ops.sla_risks + data.ai_performance.execution_failures;

  return (
    <section className="relative overflow-hidden rounded-[28px] border border-[#E4E2DA] bg-[#F7F6F0] p-5 shadow-[0_14px_40px_rgba(32,35,28,0.08)] dark:border-[var(--border)] dark:bg-[var(--surface)] sm:p-6">
      <div className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-violet-500/15 blur-3xl" />
      <div className="relative flex flex-col gap-5 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="mb-3 inline-flex rounded-full border border-violet-200 bg-white px-3 py-1 text-[11px] font-black uppercase tracking-[.16em] text-[#6D28D9] shadow-sm dark:border-violet-300/15 dark:bg-violet-500/10">
            Admin Command Center
          </div>
          <h1 className="max-w-3xl text-3xl font-black tracking-[-0.06em] text-[#22241F] dark:text-[var(--fg-primary)] sm:text-4xl">
            {attentionTotal > 0
              ? `${formatNumber(attentionTotal)} operational items need attention.`
              : "Support operations are quiet right now."}
          </h1>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-muted">
            Monitor AI and human support work across {data.workspace.name}, then jump straight into the queue, approval, or SLA surface that owns the next action.
          </p>
          <div className="mt-4">
            <WorkspaceContext workspace={data.workspace} />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={onRefresh} className="button-secondary">
            Refresh
          </button>
          <Link href="/dashboard/tickets" className="button-primary inline-flex items-center gap-2">
            Open inbox <ArrowRight size={15} />
          </Link>
        </div>
      </div>
    </section>
  );
}

function MetricCard({
  label,
  value,
  detail,
  href,
  tone = "neutral",
}: {
  label: string;
  value: number;
  detail: string;
  href: string;
  tone?: "neutral" | "danger" | "ai";
}) {
  const toneClass =
    tone === "danger"
      ? "border-red-500/18 bg-red-50/80 text-red-700 dark:bg-red-500/10 dark:text-red-300"
      : tone === "ai"
        ? "border-violet-500/18 bg-violet-50/80 text-violet-700 dark:bg-violet-500/10 dark:text-violet-200"
        : "border-border bg-surface text-foreground";

  return (
    <Link
      href={href}
      className={`interactive-strong group rounded-2xl border p-3.5 shadow-[0_1px_2px_rgba(32,35,28,0.04)] hover:bg-surface-hover ${toneClass}`}
      aria-label={`${label}: ${value}. ${detail}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[.14em] text-muted">{label}</p>
          <p className="mt-1.5 text-[26px] font-black tracking-[-0.06em]">{formatNumber(value)}</p>
        </div>
        <ArrowRight size={15} className="mt-1 text-muted transition group-hover:translate-x-0.5 group-hover:text-accent" />
      </div>
      <p className="mt-1.5 text-xs font-medium text-muted">{detail}</p>
    </Link>
  );
}

function OperationsMetrics({ data }: { data: CommandCenter }) {
  const ops = data.operations;
  return (
    <section aria-labelledby="current-operations-heading">
      <h2 id="current-operations-heading" className="sr-only">Current operations</h2>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <MetricCard label="Open conversations" value={ops.open_conversations} detail={ops.open_conversations ? "Active support workload now." : "No active support conversations yet."} href="/dashboard/tickets" />
        <MetricCard label="AI handling now" value={ops.ai_handling_now} detail={ops.ai_handling_now ? "Owned by SupGent AI." : "SupGent is ready when conversations arrive."} href="/dashboard/tickets?owner_type=ai" tone="ai" />
        <MetricCard label="Human handling" value={ops.human_handling_now} detail="Currently owned by teammates." href="/dashboard/tickets?owner_type=human" />
        <MetricCard label="Waiting approval" value={ops.waiting_approval} detail="Supervisor decisions pending." href="/dashboard/approvals" tone={ops.waiting_approval ? "danger" : "neutral"} />
        <MetricCard label="SLA risk" value={ops.sla_risks} detail="Approaching or past service target." href="/dashboard/sla" tone={ops.sla_risks ? "danger" : "neutral"} />
      </div>
    </section>
  );
}

function AIOperationsCard({ data }: { data: CommandCenter }) {
  const aiLive = data.workspace.ai_enabled;
  const performance = data.ai_performance;

  return (
    <section className="relative overflow-hidden rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="ai-operations-heading">
      <div className="pointer-events-none absolute -right-20 -top-24 h-72 w-72 rounded-full bg-[#6D28D9]/15 blur-3xl" />
      <div className="relative">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <span className="grid h-10 w-10 place-items-center rounded-2xl bg-[#6D28D9] text-white shadow-[var(--shadow-sm)]">
                <Bot size={20} />
              </span>
              <div>
                <h2 id="ai-operations-heading" className="text-lg font-black tracking-[-0.04em]">SupGent AI</h2>
                <p className="text-xs text-muted">Live automation health for support operations.</p>
              </div>
            </div>
          </div>
          <StatusBadge variant={aiLive ? "default" : "warning"} showDot>
            {aiLive ? "Live" : "Paused"}
          </StatusBadge>
        </div>

        <div className="mt-7 grid gap-4 md:grid-cols-[1fr_.9fr]">
          <div>
            <p className="text-[12px] font-bold uppercase tracking-[.14em] text-muted">AI-owned conversations</p>
            <div className="mt-2 flex items-end gap-3">
              <span className="text-[48px] font-black leading-none tracking-[-0.08em]">{formatNumber(data.operations.ai_handling_now)}</span>
              <span className="pb-2 text-sm font-semibold text-muted">active now</span>
            </div>
            <p className="mt-3 max-w-md text-sm leading-6 text-muted">
              {aiLive
                ? data.operations.ai_handling_now
                  ? "SupGent is actively handling conversations while supervisors watch exceptions."
                  : "SupGent is enabled and ready to take work when conversations arrive."
                : "Workspace AI is paused. Existing dashboard state remains visible for review."}
            </p>
          </div>

          <div className="grid gap-2">
            <AIMicroMetric label="Autonomous resolution" value={formatPercent(performance.autonomous_resolution_rate)} detail="Supported when backend can prove it" />
            <AIMicroMetric label="Handoff rate" value={formatPercent(performance.handoff_rate)} detail="AI to human operational flow" />
            <AIMicroMetric label="Policy blocked" value={formatNumber(performance.policy_blocked)} detail="Governance stopped execution" />
            <AIMicroMetric label="Execution failures" value={formatNumber(performance.execution_failures)} detail="Tool execution needs review" danger={performance.execution_failures > 0} />
          </div>
        </div>
      </div>
    </section>
  );
}

function OperationsSnapshot({ data }: { data: CommandCenter }) {
  const ops = data.operations;
  const total = Math.max(ops.open_conversations, 1);
  const aiShare = Math.round((ops.ai_handling_now / total) * 100);
  const humanShare = Math.round((ops.human_handling_now / total) * 100);

  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="operations-snapshot-heading">
      <div className="flex items-center gap-2">
        <Users size={18} className="text-[#6D28D9]" />
        <h2 id="operations-snapshot-heading" className="text-lg font-black tracking-[-0.04em]">Operational mix</h2>
      </div>
      <p className="mt-1 text-xs text-muted">Current ownership from the command-center snapshot. Time-series trend data is not exposed here.</p>
      <div className="mt-5 space-y-4">
        {[
          { label: "AI owned", value: ops.ai_handling_now, share: aiShare, className: "bg-[#6D28D9]" },
          { label: "Human owned", value: ops.human_handling_now, share: humanShare, className: "bg-[#20231C]" },
          { label: "Waiting on customer", value: ops.waiting_customer, share: Math.round((ops.waiting_customer / total) * 100), className: "bg-[#B7791F]" },
        ].map((item) => (
          <div key={item.label}>
            <div className="flex items-center justify-between gap-3 text-xs font-bold">
              <span className="text-muted">{item.label}</span>
              <span>{formatNumber(item.value)}</span>
            </div>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-[#ECEAE3] dark:bg-[var(--surface-2)]">
              <div className={`h-full rounded-full ${item.className}`} style={{ width: `${Math.min(Math.max(item.share, 0), 100)}%` }} />
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

function SnapshotReadinessPanels() {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.05)] dark:border-[var(--border)] dark:bg-[var(--surface)]">
        <h2 className="text-base font-black tracking-[-0.03em]">Channels</h2>
        <p className="mt-2 text-sm leading-6 text-muted">
          Channel distribution is not included in the Command Center snapshot.
        </p>
        <Link href="/dashboard/channels" className="mt-4 inline-flex text-xs font-black text-[#6D28D9] hover:underline">Open channel settings</Link>
      </section>
      <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.05)] dark:border-[var(--border)] dark:bg-[var(--surface)]">
        <h2 className="text-base font-black tracking-[-0.03em]">Knowledge</h2>
        <p className="mt-2 text-sm leading-6 text-muted">
          Knowledge document counts are not included in this snapshot.
        </p>
        <Link href="/dashboard/memory" className="mt-4 inline-flex text-xs font-black text-[#6D28D9] hover:underline">Open knowledge</Link>
      </section>
    </div>
  );
}

function AIMicroMetric({ label, value, detail, danger = false }: { label: string; value: string; detail: string; danger?: boolean }) {
  return (
    <div className={`rounded-2xl border px-4 py-3 ${danger ? "border-red-500/20 bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-300" : "border-border bg-surface-secondary"}`}>
      <div className="flex items-baseline justify-between gap-4">
        <span className="text-xs font-bold text-muted">{label}</span>
        <strong className="text-lg tracking-[-0.04em]">{value}</strong>
      </div>
      <p className="mt-1 text-[10px] font-medium text-muted">{detail}</p>
    </div>
  );
}

function AttentionCenter({ items }: { items: DashboardAttentionItem[] }) {
  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="attention-heading">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <AlertTriangle size={18} className="text-amber-600" />
            <h2 id="attention-heading" className="text-lg font-black tracking-[-0.04em]">Attention center</h2>
          </div>
          <p className="mt-1 text-xs text-muted">Prioritized issues that need a human glance.</p>
        </div>
        <Link href="/dashboard/tickets" className="text-xs font-bold text-accent hover:underline">Open inbox</Link>
      </div>

      {items.length === 0 ? (
        <div className="mt-5 rounded-2xl border border-emerald-500/20 bg-emerald-50 p-5 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">
          <ShieldCheck className="mb-3" size={22} />
          <p className="font-black">Nothing needs your attention</p>
          <p className="mt-1 text-sm">Approvals, handoffs, SLA risk, and AI execution pressure are clear in this snapshot.</p>
        </div>
      ) : (
        <div className="mt-5 space-y-3">
          {items.map((item) => (
            <Link
              key={`${item.type}-${item.action_key}`}
              href={actionHref(item.action_key)}
              className={`interactive-strong group flex items-center gap-3 rounded-2xl border p-3.5 ${attentionTone(item.severity)}`}
            >
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-surface text-current">
                {item.severity === "high" ? <AlertTriangle size={18} /> : <Clock3 size={18} />}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-black">{item.title}</span>
                <span className="mt-0.5 block text-xs font-semibold opacity-75">{humanize(item.type)} · {humanize(item.severity)}</span>
              </span>
              <strong className="text-xl tracking-[-0.05em]">{formatNumber(item.count)}</strong>
              <ArrowRight size={14} className="shrink-0 opacity-45 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}

function QueueOperations({ queues }: { queues: DashboardQueue[] }) {
  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="queue-operations-heading">
      <div className="flex items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Gauge size={18} className="text-accent" />
            <h2 id="queue-operations-heading" className="text-lg font-black tracking-[-0.04em]">Queue operations</h2>
          </div>
          <p className="mt-1 text-xs text-muted">AI and human workload by queue.</p>
        </div>
        <Link href="/dashboard/queues" className="text-xs font-bold text-accent hover:underline">Manage queues</Link>
      </div>

      {queues.length === 0 ? (
        <div className="mt-5 rounded-2xl border border-dashed border-border bg-surface-secondary p-6 text-sm text-muted">
          No queue activity yet. General Support will appear here once conversations start flowing.
        </div>
      ) : (
        <div className="mt-5 grid gap-3">
          {queues.slice(0, 6).map((queue) => (
            <QueueRow key={queue.queue_id} queue={queue} />
          ))}
        </div>
      )}
    </section>
  );
}

function QueueRow({ queue }: { queue: DashboardQueue }) {
  const aiShare = queue.active > 0 ? Math.round((queue.ai / queue.active) * 100) : 0;
  return (
    <Link href={`/dashboard/tickets?queue_id=${queue.queue_id}`} className="interactive-strong group rounded-2xl border border-border bg-surface-secondary p-3.5 hover:bg-surface-hover">
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="truncate text-sm font-black">{queue.display_name || humanize(queue.queue_name)}</h3>
            <StatusBadge variant={queue.ai_enabled ? "default" : "gray"}>{queue.ai_enabled ? "AI enabled" : "Human only"}</StatusBadge>
          </div>
          <p className="mt-1 text-xs text-muted">{formatNumber(queue.active)} active · {formatNumber(queue.available_agents)} agents available</p>
        </div>
        <div className="grid grid-cols-4 gap-2 text-center text-xs md:min-w-[360px]">
          <QueueCell label="AI" value={queue.ai} />
          <QueueCell label="Human" value={queue.human} />
          <QueueCell label="Approvals" value={queue.waiting_approval} danger={queue.waiting_approval > 0} />
          <QueueCell label="SLA risks" value={queue.sla_risks} danger={queue.sla_risks > 0} />
        </div>
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-surface-hover" aria-label={`${aiShare}% handled by AI`}>
        <div className="h-full rounded-full bg-[#6D28D9]" style={{ width: `${Math.min(Math.max(aiShare, 0), 100)}%` }} />
      </div>
    </Link>
  );
}

function QueueCell({ label, value, danger = false }: { label: string; value: number; danger?: boolean }) {
  return (
    <div className={`rounded-2xl bg-surface px-3 py-2 ${danger ? "text-red-600 dark:text-red-300" : ""}`}>
      <div className="font-black">{formatNumber(value)}</div>
      <div className="mt-0.5 text-[10px] font-bold uppercase tracking-[.12em] text-muted">{label}</div>
    </div>
  );
}

function RecentActivity({ items }: { items: DashboardActivity[] }) {
  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="recent-activity-heading">
      <div className="flex items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Radio size={18} className="text-accent" />
            <h2 id="recent-activity-heading" className="text-lg font-black tracking-[-0.04em]">Recent AI activity</h2>
          </div>
          <p className="mt-1 text-xs text-muted">Safe operational timeline from governed executions.</p>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-3 py-1 text-[11px] font-bold text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Snapshot
        </span>
      </div>

      {items.length === 0 ? (
        <div className="mt-5 rounded-2xl border border-dashed border-border bg-surface-secondary p-6 text-sm text-muted">
          No AI execution activity yet. Activity will appear here once SupGent starts helping with conversations.
        </div>
      ) : (
        <div className="mt-5 space-y-4">
          {items.slice(0, 8).map((item) => (
            <div key={`${item.execution_id ?? item.event}-${item.occurred_at}`} className="grid grid-cols-[4.75rem_1fr] gap-3">
              <time className="pt-0.5 text-xs font-bold text-muted" dateTime={item.occurred_at}>{timeAgo(item.occurred_at)}</time>
              <div className="relative border-l border-border pb-4 pl-4 last:pb-0">
                <span className="absolute -left-[5px] top-1 h-2.5 w-2.5 rounded-full bg-[#6D28D9]" />
                <p className="text-sm font-black">{item.label}</p>
                <p className="mt-1 text-xs text-muted">{humanize(item.status)}{item.ticket_id ? " · Ticket linked" : ""}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export function AdminCompanyOverview() {
  const query = useCommandCenter();

  if (query.isLoading) {
    return <CommandCenterSkeleton />;
  }

  if (query.isError || !query.data) {
    return (
      <>
        <PageHeader title="Command Center" description="Monitor AI and human support operations." onRefresh={() => query.refetch()} />
        <ErrorState retry={() => query.refetch()} detail="The command center snapshot is unavailable right now." />
      </>
    );
  }

  const data = query.data;

  return (
    <>
      <div className="space-y-4 rounded-[30px] bg-[#F6F5EF] p-3 dark:bg-transparent sm:p-4">
        <h1 className="sr-only">Command Center</h1>
        <AdminHero data={data} onRefresh={() => query.refetch()} />
        <OperationsMetrics data={data} />

        <div className="grid gap-4 xl:grid-cols-[1.15fr_.85fr]">
          <AIOperationsCard data={data} />
          <AttentionCenter items={data.attention ?? []} />
        </div>

        <div className="grid gap-4 xl:grid-cols-[minmax(0,1.2fr)_minmax(20rem,.8fr)]">
          <OperationsSnapshot data={data} />
          <SnapshotReadinessPanels />
        </div>

        <CommandCenterPriorityWork title="Priority work" />

        <div className="grid gap-4 xl:grid-cols-[1fr_.9fr]">
          <QueueOperations queues={data.queues ?? []} />
          <RecentActivity items={data.recent_activity ?? []} />
        </div>
      </div>
    </>
  );
}
