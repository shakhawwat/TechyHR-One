"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight, RefreshCw } from "lucide-react";
import { CommandCenterPriorityWork } from "@/components/dashboard/command-center-priority-work";
import { ErrorState } from "@/components/ui/states";
import { useSupervisorDashboard } from "@/hooks/use-supervisor-dashboard";
import { formatDate } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import {
  ApprovalSummary,
  AttentionCenter,
  HandoffSummary,
  QueueOperations,
  SLASummary,
  SupervisorAISummary,
  SupervisorMetrics,
  SupervisorOperationsSnapshot,
  SupervisorReadinessPanels,
  WorkloadSummary,
} from "./supervisor-sections";
import { SupervisorSkeleton } from "./supervisor-skeleton";

type PeriodKey = "24h" | "7d" | "30d";

const PERIOD_OPTIONS: Array<{ value: PeriodKey; label: string; days: number }> = [
  { value: "24h", label: "Last 24 hours", days: 1 },
  { value: "7d", label: "Last 7 days", days: 7 },
  { value: "30d", label: "Last 30 days", days: 30 },
];

function periodParams(period: PeriodKey) {
  const option = PERIOD_OPTIONS.find((item) => item.value === period) ?? PERIOD_OPTIONS[2];
  const end = new Date();
  const start = new Date(end);
  start.setDate(start.getDate() - option.days);
  return {
    start_at: start.toISOString(),
    end_at: end.toISOString(),
  };
}

export function SupervisorDashboard() {
  const [period, setPeriod] = useState<PeriodKey>("30d");
  const params = useMemo(() => periodParams(period), [period]);
  const dashboard = useSupervisorDashboard(params);
  const { user } = useAuth();

  if (dashboard.isLoading && !dashboard.data) return <SupervisorSkeleton />;

  if (dashboard.isError && !dashboard.data) {
    return (
      <ErrorState
        title="Support operations unavailable"
        detail="The supervisor dashboard snapshot could not be loaded."
        retry={() => dashboard.refetch()}
      />
    );
  }

  const data = dashboard.data;
  if (!data) return null;
  const firstName = user?.full_name?.trim().split(/\s+/)[0] || "there";
  const slaPressure = data.sla.at_risk + data.sla.breached;
  const attentionTotal =
    (data.attention ?? []).reduce((total, item) => total + item.count, 0) ||
    data.approvals.waiting + data.handoffs.pending + slaPressure;

  return (
    <div className="space-y-5 rounded-[30px] bg-[#F6F5EF] p-3 dark:bg-transparent sm:p-4">
      <h1 className="sr-only">Command Center</h1>
      <section className="relative overflow-hidden rounded-[28px] border border-[#E4E2DA] bg-[#F7F6F0] p-5 shadow-[0_14px_40px_rgba(32,35,28,0.08)] dark:border-[var(--border)] dark:bg-[var(--surface)] sm:p-6">
        <div className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-violet-500/15 blur-3xl" />
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="mb-3 inline-flex rounded-full border border-violet-200 bg-white px-3 py-1 text-[11px] font-black uppercase tracking-[.16em] text-[#6D28D9] shadow-sm dark:border-violet-300/15 dark:bg-violet-500/10">
              Support Lead
            </div>
            <h1 className="max-w-3xl text-3xl font-black tracking-[-0.06em] text-[#22241F] dark:text-[var(--fg-primary)] sm:text-4xl">
              {attentionTotal > 0
                ? `${firstName}, ${attentionTotal.toLocaleString()} items need your attention.`
                : `${firstName}, support operations are quiet.`}
            </h1>
            <p className="mt-3 max-w-2xl text-sm leading-6 text-muted">
              {data.approvals.waiting.toLocaleString()} approvals · {data.handoffs.pending.toLocaleString()} handoffs · {slaPressure.toLocaleString()} SLA risks across AI and human support.
            </p>
            <p className="mt-2 text-xs text-muted">
              Snapshot period: {formatDate(data.period.start_at)} to {formatDate(data.period.end_at)}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="text-xs font-bold uppercase text-muted">
              Period
              <select
                className="field mt-1 h-10 min-h-0 min-w-40 text-sm normal-case"
                value={period}
                onChange={(event) => setPeriod(event.target.value as PeriodKey)}
              >
                {PERIOD_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>
            <button type="button" className="button-secondary mt-5 inline-flex items-center gap-2" onClick={() => dashboard.refetch()}>
              <RefreshCw size={15} /> Refresh
            </button>
            <Link href="/dashboard/tickets" className="button-primary mt-5 inline-flex items-center gap-2">
              Open inbox <ArrowRight size={15} />
            </Link>
          </div>
        </div>
      </section>

      <SupervisorMetrics dashboard={data} />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.05fr)_minmax(22rem,.95fr)]">
        <AttentionCenter items={data.attention} />
        <WorkloadSummary workload={data.workload} />
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(20rem,.8fr)]">
        <SupervisorOperationsSnapshot dashboard={data} />
        <SupervisorReadinessPanels />
      </div>

      <CommandCenterPriorityWork title="Priority work" />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(23rem,.8fr)]">
        <QueueOperations queues={data.queues} />
        <div className="space-y-5">
          <ApprovalSummary approvals={data.approvals} />
          <HandoffSummary handoffs={data.handoffs} />
          <SLASummary sla={data.sla} />
          <SupervisorAISummary ai={data.ai} />
        </div>
      </div>
    </div>
  );
}
