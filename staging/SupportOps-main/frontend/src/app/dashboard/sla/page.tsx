"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { CircleAlert, Clock3, ShieldCheck, TimerOff } from "lucide-react";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { MetricCard, MetricGrid } from "@/components/ui/metric-card";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";
import { useAnalytics } from "@/hooks/use-analytics";
import { formatDuration, formatPercent, humanize } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type { QueueMetrics, SlaMetrics } from "@/types/domain";

function optionalDuration(seconds: number | null | undefined) {
  return seconds == null ? "Unavailable" : formatDuration(seconds * 1000);
}

function queueRows(metrics: SlaMetrics) {
  return Object.keys(metrics.breaches_by_queue)
    .map((name) => ({ name, breaches: metrics.breaches_by_queue[name] ?? 0 }))
    .sort((a, b) => b.breaches - a.breaches || a.name.localeCompare(b.name));
}

export default function SlaPage() {
  const router = useRouter();
  const { user, role } = useAuth();
  const effectiveRole = role ?? user?.role;
  const canView = effectiveRole === "supervisor" || effectiveRole === "administrator";
  const sla = useAnalytics<SlaMetrics>("sla", undefined, { enabled: canView });
  const queues = useAnalytics<QueueMetrics>("queues", undefined, { enabled: canView });

  useEffect(() => {
    if (effectiveRole === "support_agent") {
      router.replace("/dashboard/tickets?notice=sla_access_restricted");
    }
  }, [effectiveRole, router]);

  const refreshAll = () => {
    sla.refetch();
    queues.refetch();
  };

  return (
    <>
      <PageHeader
        eyebrow="Service levels"
        title="Service Levels"
        description="Monitor SLA risk, warnings, breaches, and queue pressure."
        onRefresh={refreshAll}
      />

      {!canView ? (
        <ErrorState title="Access restricted" detail="SLA operations require a Supervisor or Administrator role." />
      ) : sla.isLoading || queues.isLoading ? (
        <LoadingSkeleton rows={7} />
      ) : sla.isError ? (
        <ErrorState title="Unable to load SLA operations" detail="SLA metrics could not be loaded." retry={() => sla.refetch()} />
      ) : sla.data ? (
        <div className="space-y-5">
          <MetricGrid>
            <MetricCard label="At risk" value={sla.data.active_at_risk_tickets} sub="Active conversations needing SLA attention" icon={Clock3} tone={sla.data.active_at_risk_tickets > 0 ? "warn" : "good"} />
            <MetricCard label="Warnings" value={sla.data.warnings} sub="SLA warnings requiring attention" icon={CircleAlert} tone={sla.data.warnings > 0 ? "warn" : "good"} />
            <MetricCard label="Breached" value={sla.data.breaches} sub="SLA breaches" icon={TimerOff} tone={sla.data.breaches > 0 ? "danger" : "good"} />
            <MetricCard label="Breach rate" value={formatPercent(sla.data.breach_rate)} sub="Current SLA breach rate" icon={ShieldCheck} />
          </MetricGrid>

          {sla.data.active_at_risk_tickets === 0 && sla.data.warnings === 0 && sla.data.breaches === 0 ? (
            <EmptyState title="No SLA risks right now" detail="There are currently no SLA warnings or breaches requiring attention. New SLA risks will appear here when they need review." />
          ) : (
            <section className="panel p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <h2 className="text-xl font-extrabold">Intervention queue</h2>
                  <p className="mt-1 text-sm text-muted">Review conversations that need SLA attention.</p>
                </div>
                <Link href="/dashboard/tickets?sla_risk=true" className="button-primary w-fit">View SLA-risk tickets</Link>
              </div>
              <dl className="mt-5 grid gap-3 sm:grid-cols-3">
                <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Average overdue</dt><dd className="mt-1 font-bold">{optionalDuration(sla.data.average_time_overdue)}</dd></div>
                <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Warning lead time</dt><dd className="mt-1 font-bold">{optionalDuration(sla.data.average_time_remaining_at_warning)}</dd></div>
                <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Oldest breach age</dt><dd className="mt-1 font-bold">{optionalDuration(sla.data.oldest_breached_ticket_age_seconds)}</dd></div>
              </dl>
            </section>
          )}

          <section className="panel p-5">
            <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <h2 className="text-xl font-extrabold">Queue SLA pressure</h2>
                <p className="mt-1 text-sm text-muted">Monitor SLA pressure across support queues.</p>
              </div>
              {queues.isError && <StatusBadge variant="warning">Queue metrics unavailable</StatusBadge>}
            </div>
            {queueRows(sla.data).length === 0 && !queues.data ? (
              <div className="rounded-2xl border border-dashed border-[var(--border)] bg-[var(--surface-2)] p-6 text-center text-muted">No queue-level SLA pressure reported.</div>
            ) : (
              <div className="overflow-x-auto">
                <table>
                  <thead>
                    <tr>
                      <th>Queue</th>
                      <th>Breaches</th>
                      <th>Waiting</th>
                      <th>Active work</th>
                      <th>Open queue</th>
                    </tr>
                  </thead>
                  <tbody>
                    {queueRows(sla.data).map((row) => {
                      const queueMetric = queues.data?.queues.find((queue) => queue.queue_name === row.name);
                      return (
                        <tr key={row.name}>
                          <td className="font-bold">{humanize(row.name)}</td>
                          <td><StatusBadge variant={row.breaches > 0 ? "danger" : "default"}>{row.breaches > 0 ? `${row.breaches} breached` : "No SLA issues"}</StatusBadge></td>
                          <td>{queueMetric?.unassigned_waiting ?? "Unavailable"}</td>
                          <td>{queueMetric?.active_assignments ?? "Unavailable"}</td>
                          <td>{queueMetric ? <Link href={`/dashboard/tickets?queue_id=${queueMetric.queue_id}&sla_risk=true`} className="text-sm font-bold text-[var(--accent)] hover:underline">View tickets</Link> : "Unavailable"}</td>
                        </tr>
                      );
                    })}
                    {queues.data?.queues.filter((queue) => !sla.data?.breaches_by_queue[queue.queue_name]).map((queue) => (
                      <tr key={queue.queue_id}>
                        <td className="font-bold">{humanize(queue.queue_name)}</td>
                        <td><StatusBadge>No SLA issues</StatusBadge></td>
                        <td>{queue.unassigned_waiting}</td>
                        <td>{queue.active_assignments}</td>
                        <td><Link href={`/dashboard/tickets?queue_id=${queue.queue_id}&sla_risk=true`} className="text-sm font-bold text-[var(--accent)] hover:underline">View tickets</Link></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      ) : null}
    </>
  );
}
