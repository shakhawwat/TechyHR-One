"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { Bot, Inbox, ShieldCheck, UsersRound } from "lucide-react";
import { apiRequest } from "@/lib/api/client";
import { ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { MetricCard, MetricGrid } from "@/components/ui/metric-card";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";
import { useAgents } from "@/hooks/use-agents";
import { humanize } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type {
  QueueAIHandlingMode,
  QueueWorkloadRead,
  SupportAgentProfile,
  SupportQueue,
  SupportQueueCreate,
  SupportQueueUpdate,
} from "@/types/domain";
import { AgentConfig } from "./agent-config";

function aiModeLabel(value: QueueAIHandlingMode) {
  return value === "human_only" ? "Human only" : "AI + Human";
}

function membersForQueue(agents: SupportAgentProfile[] | undefined, queueId: string) {
  return (agents ?? []).flatMap((agent) =>
    (agent.queue_memberships ?? [])
      .filter((membership) => membership.is_active && membership.queue_id === queueId)
      .map((membership) => ({ agent, membership })),
  );
}

function workloadFor(workloads: QueueWorkloadRead[], queueId: string) {
  return workloads.find((item) => item.queue.id === queueId);
}

export default function QueuesPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, role } = useAuth();
  const effectiveRole = role ?? user?.role;
  const canManage = effectiveRole === "administrator";
  const canView = canManage || effectiveRole === "supervisor";
  const [error, setError] = useState<string | null>(null);
  const [newQueueName, setNewQueueName] = useState("");
  const [newQueueDisplayName, setNewQueueDisplayName] = useState("");

  useEffect(() => {
    if (effectiveRole === "support_agent") {
      router.replace("/dashboard/tickets?notice=queue_access_restricted");
    }
  }, [effectiveRole, router]);

  const queues = useQuery({
    queryKey: ["assignments", "queues"],
    queryFn: () => apiRequest<SupportQueue[]>("/assignments/queues"),
    enabled: canView,
    staleTime: 45_000,
  });
  const agents = useAgents({ enabled: canView });
  const workloadQueries = useQueries({
    queries: (queues.data ?? []).map((queue) => ({
      queryKey: ["queue", queue.id, "workload"],
      queryFn: () => apiRequest<QueueWorkloadRead>(`/assignments/queues/${queue.id}/workload`),
      enabled: canView,
      staleTime: 30_000,
    })),
  });

  const workloads = workloadQueries.flatMap((query) => query.data ? [query.data] : []);
  const workloadLoading = workloadQueries.some((query) => query.isLoading);
  const workloadError = workloadQueries.some((query) => query.isError);

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["assignments", "queues"] }),
      queryClient.invalidateQueries({ queryKey: ["queue"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard", "command-center"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard", "supervisor"] }),
      queryClient.invalidateQueries({ queryKey: ["tickets"] }),
    ]);
  };

  const updateQueue = useMutation({
    mutationFn: ({ queue, body }: { queue: SupportQueue; body: SupportQueueUpdate }) =>
      apiRequest<SupportQueue>(`/assignments/queues/${queue.id}`, { method: "PATCH", body }),
    onSuccess: async () => {
      setError(null);
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Queue could not be updated."),
  });

  const createQueue = useMutation({
    mutationFn: () => {
      const displayName = newQueueDisplayName.trim();
      const name = newQueueName.trim();
      return apiRequest<SupportQueue>("/assignments/queues", {
        method: "POST",
        body: {
          name,
          display_name: displayName || name,
          is_active: true,
          requires_supervisor: false,
          ai_handling_mode: "ai_allowed",
          max_active_assignments_per_agent: 10,
          description: null,
        } satisfies SupportQueueCreate,
      });
    },
    onSuccess: async () => {
      setError(null);
      setNewQueueName("");
      setNewQueueDisplayName("");
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Queue could not be created."),
  });

  const activeQueues = (queues.data ?? []).filter((queue) => queue.is_active).length;
  const totalWaiting = workloads.reduce((sum, item) => sum + (item.unassigned_waiting_count ?? 0), 0);
  const totalActive = workloads.reduce((sum, item) => sum + item.active_assignment_count, 0);
  const humanOnly = (queues.data ?? []).filter((queue) => queue.ai_handling_mode === "human_only").length;

  const sortedQueues = useMemo(() => [...(queues.data ?? [])].sort((a, b) => a.display_name.localeCompare(b.display_name)), [queues.data]);

  return (
    <>
      <PageHeader
        eyebrow="Queues"
        title="Queues / Routing"
        description="See where work is routed, who covers each queue, and whether AI can participate."
        onRefresh={() => { queues.refetch(); agents.refetch(); workloadQueries.forEach((query) => query.refetch()); }}
      />

      {!canView ? (
        <ErrorState title="Access restricted" detail="Queue operations require a Supervisor or Administrator role." />
      ) : queues.isLoading || agents.isLoading ? (
        <LoadingSkeleton rows={7} />
      ) : queues.isError ? (
        <ErrorState title="Unable to load queues" detail="Queue data could not be loaded." retry={() => queues.refetch()} />
      ) : (
        <div className="space-y-5">
          {error && <div role="alert" className="rounded-xl bg-red-50 p-4 text-sm text-red-800">{error}</div>}
          <MetricGrid>
            <MetricCard label="Active queues" value={activeQueues} sub="Backend queue state" icon={Inbox} />
            <MetricCard label="Waiting work" value={workloadLoading || workloadError ? "Unavailable" : totalWaiting} sub="From queue workload API" icon={ShieldCheck} tone={totalWaiting > 0 ? "warn" : "good"} />
            <MetricCard label="Active work" value={workloadLoading || workloadError ? "Unavailable" : totalActive} sub="Current assignments in queues" icon={UsersRound} />
            <MetricCard label="Human-only queues" value={humanOnly} sub="Queue AI handling mode" icon={Bot} />
          </MetricGrid>

          {canManage && (
            <section className="panel p-5">
              <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
                <div>
                  <h2 className="text-xl font-extrabold">Create queue</h2>
                  <p className="mt-1 text-sm text-muted">Creation uses the backend queue contract. Detailed routing rules stay backend-owned.</p>
                </div>
                <div className="grid gap-3 sm:grid-cols-[12rem_16rem_auto]">
                  <label className="text-sm font-bold">Name<input className="field mt-1 h-10 min-h-0" value={newQueueName} onChange={(event) => setNewQueueName(event.target.value)} placeholder="returns_team" /></label>
                  <label className="text-sm font-bold">Display name<input className="field mt-1 h-10 min-h-0" value={newQueueDisplayName} onChange={(event) => setNewQueueDisplayName(event.target.value)} placeholder="Returns Team" /></label>
                  <button className="button-primary self-end" disabled={createQueue.isPending || newQueueName.trim().length < 2} onClick={() => createQueue.mutate()}>
                    {createQueue.isPending ? "Creating..." : "Create queue"}
                  </button>
                </div>
              </div>
            </section>
          )}

          <section className="panel p-5">
            <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <h2 className="text-xl font-extrabold">Queue operations</h2>
                <p className="mt-1 text-sm text-muted">Capacity, waiting work, and active assignments come from backend workload data.</p>
              </div>
              {workloadError && <StatusBadge variant="warning">Some workload unavailable</StatusBadge>}
            </div>

            {sortedQueues.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-[var(--border)] bg-[var(--surface-2)] p-6 text-center text-muted">No queue data available.</div>
            ) : (
              <div className="overflow-x-auto">
                <table>
                  <thead>
                    <tr>
                      <th>Queue</th>
                      <th>AI handling</th>
                      <th>Work</th>
                      <th>Capacity</th>
                      <th>Members</th>
                      <th>SLA pressure</th>
                      <th>Open work</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sortedQueues.map((queue) => {
                      const workload = workloadFor(workloads, queue.id);
                      const members = membersForQueue(agents.data, queue.id);
                      return (
                        <tr key={queue.id}>
                          <td>
                            <p className="font-bold">{queue.display_name}</p>
                            <p className="text-xs text-muted">{queue.description ?? humanize(queue.name)}</p>
                            <div className="mt-2 flex flex-wrap gap-1.5">
                              <StatusBadge variant={queue.is_active ? "default" : "gray"}>{queue.is_active ? "Active" : "Inactive"}</StatusBadge>
                              {queue.requires_supervisor && <StatusBadge variant="warning">Supervisor required</StatusBadge>}
                            </div>
                          </td>
                          <td>
                            {canManage ? (
                              <select
                                aria-label={`AI handling for ${queue.display_name}`}
                                className="field h-10 min-h-0"
                                disabled={updateQueue.isPending}
                                value={queue.ai_handling_mode}
                                onChange={(event) => updateQueue.mutate({ queue, body: { ai_handling_mode: event.target.value as QueueAIHandlingMode } })}
                              >
                                <option value="ai_allowed">AI + Human</option>
                                <option value="human_only">Human only</option>
                              </select>
                            ) : (
                              <StatusBadge variant={queue.ai_handling_mode === "human_only" ? "warning" : "default"}>{aiModeLabel(queue.ai_handling_mode)}</StatusBadge>
                            )}
                          </td>
                          <td>
                            <p>{workload ? `${workload.active_assignment_count} active` : "Unavailable"}</p>
                            <p className="text-xs text-muted">{workload?.unassigned_waiting_count ?? "Unavailable"} waiting</p>
                          </td>
                          <td>
                            <p>{workload ? `${workload.capacity_used} / ${workload.capacity_total}` : "Unavailable"}</p>
                            <p className="text-xs text-muted">{workload?.capacity_remaining ?? "Unavailable"} remaining</p>
                            <p className="text-xs text-muted">{queue.max_active_assignments_per_agent ?? "Backend default"} max per agent</p>
                          </td>
                          <td>
                            {agents.isError ? (
                              <span className="text-muted">Unavailable</span>
                            ) : members.length === 0 ? (
                              <span className="text-muted">No members</span>
                            ) : (
                              <div className="flex flex-wrap gap-1.5">
                                {members.slice(0, 4).map(({ agent, membership }) => (
                                  <span key={membership.id} className="rounded-full border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1 text-xs font-bold">
                                    {agent.user_full_name}
                                  </span>
                                ))}
                                {members.length > 4 && <span className="text-xs text-muted">+{members.length - 4} more</span>}
                              </div>
                            )}
                          </td>
                          <td>{workload ? `${workload.busy_agent_count} busy · ${workload.available_agent_count} available` : "Unavailable"}</td>
                          <td><Link href={`/dashboard/tickets?queue_id=${queue.id}`} className="text-sm font-bold text-[var(--accent)] hover:underline">View tickets</Link></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {canManage && (
            <section className="panel p-5">
              <h2 className="text-xl font-extrabold">Queue memberships</h2>
              <p className="mt-1 text-sm text-muted">Membership add/remove uses existing assignment APIs. Backend validation remains authoritative.</p>
              <div className="mt-4">
                <AgentConfig />
              </div>
            </section>
          )}
        </div>
      )}
    </>
  );
}
