"use client";

import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  Clock3,
  Gauge,
  Handshake,
  ShieldCheck,
  Users,
  Zap,
} from "lucide-react";
import { humanize } from "@/lib/utils";
import type {
  DashboardAttentionItem,
  DashboardQueue,
  SupervisorAI,
  SupervisorApprovals,
  SupervisorDashboard,
  SupervisorHandoffs,
  SupervisorSLA,
  SupervisorWorkload,
} from "@/types/domain";

function actionHref(actionKey: string, type?: string) {
  const map: Record<string, string> = {
    open_approvals: "/dashboard/approvals",
    open_sla_risks: "/dashboard/sla",
    open_handoffs: "/dashboard/tickets?view=handoff&handoff_pending=true",
    open_inbox: "/dashboard/tickets",
    open_queues: "/dashboard/queues",
    open_workforce: "/dashboard/workforce",
  };
  if (map[actionKey]) return map[actionKey];
  if (type === "approval") return "/dashboard/approvals";
  if (type === "sla") return "/dashboard/sla";
  if (type === "queue") return "/dashboard/queues";
  if (type === "handoff") return "/dashboard/tickets?view=handoff&handoff_pending=true";
  return "/dashboard/tickets";
}

function severityTone(severity: string) {
  const normalized = severity.toLowerCase();
  if (["critical", "high", "danger"].includes(normalized)) {
    return {
      className: "border-rose-200 bg-rose-50 text-rose-700",
      label: "Critical",
      icon: AlertTriangle,
    };
  }
  if (["medium", "warning", "warn"].includes(normalized)) {
    return {
      className: "border-amber-200 bg-amber-50 text-amber-700",
      label: "Warning",
      icon: Clock3,
    };
  }
  return {
    className: "border-border bg-surface-secondary text-text-secondary",
    label: humanize(severity || "normal"),
    icon: CheckCircle2,
  };
}

function queuePressure(queue: DashboardQueue) {
  if (queue.sla_risks > 0) return { label: "SLA pressure", className: "text-rose-700" };
  if (queue.waiting_approval > 0 || queue.capacity_remaining <= 0) return { label: "Needs review", className: "text-amber-700" };
  return { label: "Normal", className: "text-emerald-700" };
}

function formatQueueName(queue: DashboardQueue) {
  return queue.display_name || queue.queue_name.replace(/^tenant_queue_/i, "").replace(/_/g, " ");
}

function MetricCard({
  label,
  value,
  detail,
  href,
  tone = "neutral",
}: {
  label: string;
  value: number | string;
  detail: string;
  href?: string;
  tone?: "neutral" | "violet" | "warning" | "danger" | "good";
}) {
  const toneClass = {
    neutral: "",
    violet: "bg-violet-50 text-violet-700 dark:bg-violet-500/10 dark:text-violet-200",
    warning: "bg-amber-50 text-amber-800 dark:bg-amber-500/10 dark:text-amber-200",
    danger: "bg-rose-50 text-rose-800 dark:bg-rose-500/10 dark:text-rose-200",
    good: "bg-emerald-50 text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-200",
  }[tone];
  const content = (
    <>
      <p className="text-xs font-bold uppercase tracking-wider text-muted">{label}</p>
      <div className="mt-2 flex items-end justify-between gap-3">
        <p className="text-2xl font-extrabold tracking-tight text-[var(--fg-primary)]">{value}</p>
        {href ? (
          <span className={`grid h-7 w-7 place-items-center rounded-full ${toneClass || "bg-surface-secondary text-muted"}`}>
            <ArrowRight size={14} className="transition group-hover:translate-x-0.5" />
          </span>
        ) : null}
      </div>
      <p className="mt-2 text-xs leading-5 text-muted">{detail}</p>
    </>
  );
  if (href) {
    return (
      <Link href={href} className="interactive-strong group rounded-2xl border border-border bg-surface p-4 text-foreground hover:bg-surface-hover">
        {content}
      </Link>
    );
  }
  return <div className="rounded-2xl border border-border bg-surface p-4 text-foreground">{content}</div>;
}

export function SupervisorMetrics({ dashboard }: { dashboard: SupervisorDashboard }) {
  return (
    <section className="grid gap-3 md:grid-cols-5" aria-label="Supervisor operations metrics">
      <MetricCard label="Active workload" value={dashboard.workload.active_conversations} detail="Conversations moving now." href="/dashboard/tickets" />
      <MetricCard label="Approvals" value={dashboard.approvals.waiting} detail={`${dashboard.approvals.urgent} urgent waiting.`} href="/dashboard/approvals" tone={dashboard.approvals.waiting ? "warning" : "neutral"} />
      <MetricCard label="Handoffs" value={dashboard.handoffs.pending} detail="AI work asking for humans." href="/dashboard/tickets?view=handoff&handoff_pending=true" tone={dashboard.handoffs.pending ? "warning" : "neutral"} />
      <MetricCard label="SLA risk" value={dashboard.sla.at_risk} detail={`${dashboard.sla.breached} breached.`} href="/dashboard/sla" tone={dashboard.sla.at_risk || dashboard.sla.breached ? "danger" : "good"} />
      <MetricCard label="Available" value={`${dashboard.workload.available_agents} agents`} detail={`${dashboard.workload.active_agents} active agents.`} href="/dashboard/workforce" tone="good" />
    </section>
  );
}

export function SupervisorOperationsSnapshot({ dashboard }: { dashboard: SupervisorDashboard }) {
  const active = Math.max(dashboard.workload.active_conversations, 1);
  const aiShare = Math.round((dashboard.ai.handling_now / active) * 100);
  const humanCount = Math.max(dashboard.workload.active_conversations - dashboard.ai.handling_now, 0);
  const humanShare = Math.round((humanCount / active) * 100);

  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="supervisor-mix-title">
      <div className="flex items-center gap-2">
        <Users size={16} className="text-[#6D28D9]" />
        <h2 id="supervisor-mix-title" className="text-lg font-extrabold">Operational mix</h2>
      </div>
      <p className="mt-1 text-xs text-muted">Current workload distribution. Trend history is not included in this snapshot.</p>
      <div className="mt-5 space-y-4">
        {[
          { label: "AI handling", value: dashboard.ai.handling_now, share: aiShare, className: "bg-[#6D28D9]" },
          { label: "Human handling", value: humanCount, share: humanShare, className: "bg-[#20231C]" },
          { label: "Available agents", value: dashboard.workload.available_agents, share: dashboard.workload.active_agents ? Math.round((dashboard.workload.available_agents / dashboard.workload.active_agents) * 100) : 0, className: "bg-emerald-600" },
        ].map((item) => (
          <div key={item.label}>
            <div className="flex items-center justify-between gap-3 text-xs font-bold">
              <span className="text-muted">{item.label}</span>
              <span>{item.value.toLocaleString()}</span>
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

export function SupervisorReadinessPanels() {
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
      <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.05)] dark:border-[var(--border)] dark:bg-[var(--surface)]">
        <h2 className="text-base font-black tracking-[-0.03em]">Channels</h2>
        <p className="mt-2 text-sm leading-6 text-muted">Channel distribution is not included in the supervisor snapshot.</p>
        <Link href="/dashboard/channels" className="mt-4 inline-flex text-xs font-black text-[#6D28D9] hover:underline">Open channels</Link>
      </section>
      <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.05)] dark:border-[var(--border)] dark:bg-[var(--surface)]">
        <h2 className="text-base font-black tracking-[-0.03em]">Knowledge</h2>
        <p className="mt-2 text-sm leading-6 text-muted">Knowledge document counts are not included in the supervisor snapshot.</p>
        <Link href="/dashboard/memory" className="mt-4 inline-flex text-xs font-black text-[#6D28D9] hover:underline">Open knowledge</Link>
      </section>
    </div>
  );
}

export function AttentionCenter({ items }: { items?: DashboardAttentionItem[] }) {
  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="supervisor-attention-title">
      <div className="mb-4 flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <AlertTriangle size={16} className="text-amber-600" />
            <h2 id="supervisor-attention-title" className="text-lg font-extrabold">Attention center</h2>
          </div>
          <p className="mt-1 text-sm text-muted">Prioritized issues that need supervisor attention.</p>
        </div>
        <Link href="/dashboard/tickets" className="text-xs font-bold text-[var(--accent)] hover:underline">Open inbox</Link>
      </div>
      {!items || items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-emerald-200 bg-emerald-50 p-5">
          <p className="font-bold text-emerald-900">Nothing needs intervention right now.</p>
          <p className="mt-1 text-sm text-emerald-800">Approvals, handoffs, and SLA risk are clear right now.</p>
        </div>
      ) : (
        <div className="divide-y divide-[var(--border)]">
          {items.map((item) => {
            const tone = severityTone(item.severity);
            const Icon = tone.icon;
            return (
              <Link key={`${item.type}:${item.title}`} href={actionHref(item.action_key, item.type)} className="group flex items-center gap-3 py-3 first:pt-0 last:pb-0">
                <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl border ${tone.className}`}>
                  <Icon size={16} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-bold text-[var(--fg-primary)]">{item.title}</span>
                  <span className="mt-0.5 block text-xs text-muted">{tone.label} · {humanize(item.type)} · {item.count.toLocaleString()} item(s)</span>
                </span>
                <span className="text-lg font-extrabold">{item.count}</span>
                <ArrowRight size={14} className="text-muted transition group-hover:translate-x-0.5 group-hover:text-[var(--accent)]" />
              </Link>
            );
          })}
        </div>
      )}
    </section>
  );
}

export function WorkloadSummary({ workload }: { workload: SupervisorWorkload }) {
  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="workload-summary-title">
      <div className="mb-4 flex items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <Users size={16} className="text-[var(--accent)]" />
          <h2 id="workload-summary-title" className="text-lg font-extrabold">Workload and capacity</h2>
        </div>
        <Link href="/dashboard/workforce" className="text-xs font-bold text-[var(--accent)] hover:underline">Workforce detail</Link>
      </div>
      {workload.active_conversations === 0 ? (
        <p className="rounded-2xl border border-dashed border-[var(--border)] bg-[var(--surface-2)] p-4 text-sm text-muted">No active support workload yet.</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-3">
          <MetricCard label="Active conversations" value={workload.active_conversations} detail="Work currently in motion." />
          <MetricCard label="Active agents" value={workload.active_agents} detail="Human capacity online." />
          <MetricCard label="Available agents" value={workload.available_agents} detail="Ready to take work." tone={workload.available_agents ? "good" : "warning"} />
        </div>
      )}
    </section>
  );
}

export function ApprovalSummary({ approvals }: { approvals: SupervisorApprovals }) {
  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="approval-summary-title">
      <div className="mb-4 flex items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <ShieldCheck size={16} className="text-[var(--accent)]" />
          <h2 id="approval-summary-title" className="text-lg font-extrabold">Approval operations</h2>
        </div>
        <Link href="/dashboard/approvals" className="text-xs font-bold text-[var(--accent)] hover:underline">Review approvals</Link>
      </div>
      {approvals.waiting === 0 ? (
        <p className="rounded-2xl border border-dashed border-emerald-200 bg-emerald-50 p-4 text-sm font-medium text-emerald-800">No approvals waiting.</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          <MetricCard label="Pending" value={approvals.waiting} detail="Waiting for supervisor review." href="/dashboard/approvals" tone="warning" />
          <MetricCard label="Urgent" value={approvals.urgent} detail="Highest-priority approvals waiting for review." href="/dashboard/approvals?status=pending" tone={approvals.urgent ? "danger" : "neutral"} />
        </div>
      )}
    </section>
  );
}

export function HandoffSummary({ handoffs }: { handoffs: SupervisorHandoffs }) {
  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="handoff-summary-title">
      <div className="mb-4 flex items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <Handshake size={16} className="text-[var(--accent)]" />
          <h2 id="handoff-summary-title" className="text-lg font-extrabold">Handoff operations</h2>
        </div>
        <Link href="/dashboard/tickets?view=handoff&handoff_pending=true" className="text-xs font-bold text-[var(--accent)] hover:underline">Open handoffs</Link>
      </div>
      {handoffs.pending === 0 ? (
        <p className="rounded-2xl border border-dashed border-emerald-200 bg-emerald-50 p-4 text-sm font-medium text-emerald-800">No handoffs need attention.</p>
      ) : (
        <MetricCard label="Pending handoffs" value={handoffs.pending} detail="AI-owned work requesting human support." href="/dashboard/tickets?view=handoff&handoff_pending=true" tone="warning" />
      )}
    </section>
  );
}

export function SLASummary({ sla }: { sla: SupervisorSLA }) {
  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="sla-summary-title">
      <div className="mb-4 flex items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <Gauge size={16} className="text-[var(--accent)]" />
          <h2 id="sla-summary-title" className="text-lg font-extrabold">SLA operations</h2>
        </div>
        <Link href="/dashboard/sla" className="text-xs font-bold text-[var(--accent)] hover:underline">SLA detail</Link>
      </div>
      {sla.at_risk === 0 && sla.breached === 0 ? (
        <p className="rounded-2xl border border-dashed border-emerald-200 bg-emerald-50 p-4 text-sm font-medium text-emerald-800">All queues are within SLA.</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          <MetricCard label="At risk" value={sla.at_risk} detail="Approaching service target." href="/dashboard/sla" tone="warning" />
          <MetricCard label="Breached" value={sla.breached} detail="Past service target." href="/dashboard/sla" tone={sla.breached ? "danger" : "neutral"} />
        </div>
      )}
    </section>
  );
}

export function SupervisorAISummary({ ai }: { ai: SupervisorAI }) {
  return (
    <section className="rounded-[22px] border border-[#E4E2DA] bg-white p-5 shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="ai-summary-title">
      <div className="mb-4 flex items-center gap-2">
        <Bot size={16} className="text-[var(--accent)]" />
        <h2 id="ai-summary-title" className="text-lg font-extrabold">SupGent AI impact</h2>
      </div>
      {ai.handling_now === 0 && ai.blocked === 0 && ai.failures === 0 ? (
        <p className="rounded-2xl border border-dashed border-[var(--border)] bg-[var(--surface-2)] p-4 text-sm text-muted">No AI operational pressure in this snapshot.</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-3">
          <MetricCard label="AI handling" value={ai.handling_now} detail="Conversations currently with AI." href="/dashboard/tickets?view=ai&owner_type=ai" tone="violet" />
          <MetricCard label="Blocked" value={ai.blocked} detail="Blocked AI work." tone={ai.blocked ? "warning" : "neutral"} />
          <MetricCard label="Failures" value={ai.failures} detail="AI execution failures affecting operations." tone={ai.failures ? "danger" : "neutral"} />
        </div>
      )}
    </section>
  );
}

export function QueueOperations({ queues }: { queues?: DashboardQueue[] }) {
  return (
    <section className="overflow-hidden rounded-[22px] border border-[#E4E2DA] bg-white shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="queue-operations-title">
      <div className="flex items-center justify-between gap-4 border-b border-[var(--border)] px-5 py-4">
        <div className="flex items-center gap-2">
          <Zap size={16} className="text-[var(--accent)]" />
          <h2 id="queue-operations-title" className="text-lg font-extrabold">Queue operations</h2>
        </div>
        <Link href="/dashboard/queues" className="text-xs font-bold text-[var(--accent)] hover:underline">Queue detail</Link>
      </div>
      {!queues || queues.length === 0 ? (
        <p className="m-5 rounded-2xl border border-dashed border-[var(--border)] bg-[var(--surface-2)] p-5 text-sm text-muted">No queue workload is active yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table>
            <thead>
              <tr>
                <th>Queue</th>
                <th>Active</th>
                <th>AI</th>
                <th>Human</th>
                <th>Approvals</th>
                <th>SLA</th>
                <th>Capacity</th>
                <th>Pressure</th>
              </tr>
            </thead>
            <tbody>
              {queues.map((queue) => {
                const pressure = queuePressure(queue);
                return (
                  <tr key={queue.queue_id}>
                    <td className="min-w-56">
                      <Link href={`/dashboard/tickets?queue_id=${queue.queue_id}`} className="font-semibold text-[var(--accent)] hover:underline">
                        {formatQueueName(queue)}
                      </Link>
                      <p className="mt-1 text-xs text-muted">{humanize(queue.ai_handling_mode)}</p>
                    </td>
                    <td>{queue.active}</td>
                    <td><span className="rounded-full bg-violet-50 px-2 py-1 text-xs font-bold text-violet-700">{queue.ai}</span></td>
                    <td>{queue.human}</td>
                    <td>{queue.waiting_approval}</td>
                    <td>{queue.sla_risks}</td>
                    <td className="min-w-36 text-sm">
                      {queue.capacity_used}/{queue.capacity_total}
                      <p className="mt-1 text-xs text-muted">{queue.available_agents} available · {queue.busy_agents} busy</p>
                    </td>
                    <td className={`text-sm font-bold ${pressure.className}`}>{pressure.label}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
