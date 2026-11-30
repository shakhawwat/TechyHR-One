"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Activity, CheckCircle2, Inbox, UsersRound } from "lucide-react";
import { EmployeeAvatar } from "@/components/ui/employee-avatar";
import { ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { MetricCard, MetricGrid } from "@/components/ui/metric-card";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";
import { useAgents } from "@/hooks/use-agents";
import { formatRole } from "@/lib/presentation/role-labels";
import { humanize } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type { SupportAgentProfile } from "@/types/domain";

type AvailabilityFilter = "all" | "available" | "busy" | "away" | "offline" | "not_assignable";

const FILTERS: { value: AvailabilityFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "available", label: "Available" },
  { value: "busy", label: "Busy" },
  { value: "away", label: "Away" },
  { value: "offline", label: "Offline" },
  { value: "not_assignable", label: "Not assignable" },
];

function availabilityLabel(agent: SupportAgentProfile) {
  if (!agent.user_is_active || !agent.is_assignable) return "Not assignable";
  return humanize(agent.availability_status);
}

function capacityLabel(agent: SupportAgentProfile) {
  if (agent.max_active_assignments == null) return `${agent.active_workload} active; max unavailable`;
  return `${agent.active_workload} / ${agent.max_active_assignments}`;
}

function remainingLabel(agent: SupportAgentProfile) {
  if (agent.max_active_assignments == null) return "Unavailable";
  return Math.max(agent.max_active_assignments - agent.active_workload, 0);
}

function activeMemberships(agent: SupportAgentProfile) {
  return (agent.queue_memberships ?? []).filter((membership) => membership.is_active);
}

function matchesAvailability(agent: SupportAgentProfile, filter: AvailabilityFilter) {
  if (filter === "all") return true;
  if (filter === "not_assignable") return !agent.user_is_active || !agent.is_assignable;
  return agent.user_is_active && agent.is_assignable && agent.availability_status === filter;
}

export default function WorkforcePage() {
  const router = useRouter();
  const { user, role } = useAuth();
  const effectiveRole = role ?? user?.role;
  const canView = effectiveRole === "administrator" || effectiveRole === "supervisor";
  const [availability, setAvailability] = useState<AvailabilityFilter>("all");
  const [search, setSearch] = useState("");
  const [selectedAgent, setSelectedAgent] = useState<SupportAgentProfile | null>(null);
  const agents = useAgents({ enabled: canView });

  useEffect(() => {
    if (effectiveRole === "support_agent") {
      router.replace("/dashboard/tickets?notice=workforce_access_restricted");
    }
  }, [effectiveRole, router]);

  useEffect(() => {
    if (!selectedAgent) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setSelectedAgent(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selectedAgent]);

  const rows = useMemo(() => agents.data ?? [], [agents.data]);
  const filteredRows = useMemo(() => {
    const query = search.trim().toLowerCase();
    return rows.filter((agent) => {
      const memberships = activeMemberships(agent);
      const matchesSearch =
        !query ||
        agent.user_full_name.toLowerCase().includes(query) ||
        agent.user_role.toLowerCase().includes(query) ||
        memberships.some((membership) => (membership.queue_name ?? "").toLowerCase().includes(query));
      return matchesSearch && matchesAvailability(agent, availability);
    });
  }, [availability, rows, search]);

  const availableAgents = rows.filter((agent) => agent.user_is_active && agent.is_assignable && agent.availability_status === "available").length;
  const busyAgents = rows.filter((agent) => agent.user_is_active && agent.is_assignable && agent.availability_status === "busy").length;
  const activeAssignments = rows.reduce((sum, agent) => sum + agent.active_workload, 0);
  const capacityRemaining = rows.reduce((sum, agent) => {
    if (!agent.user_is_active || !agent.is_assignable || agent.max_active_assignments == null) return sum;
    return sum + Math.max(agent.max_active_assignments - agent.active_workload, 0);
  }, 0);

  return (
    <>
      <PageHeader
        eyebrow="Workforce"
        title="Workforce"
        description="See team availability, capacity, active support load, and queue coverage."
        onRefresh={() => agents.refetch()}
      />

      {!canView ? (
        <ErrorState title="Access restricted" detail="Workforce operations require a Supervisor or Administrator role." />
      ) : agents.isLoading ? (
        <LoadingSkeleton rows={7} />
      ) : agents.isError ? (
        <ErrorState title="Unable to load workforce" detail="Workforce capacity data could not be loaded." retry={() => agents.refetch()} />
      ) : (
        <div className="space-y-5">
          <MetricGrid>
            <MetricCard label="Available agents" value={availableAgents} sub="Backend availability status" icon={CheckCircle2} tone={availableAgents > 0 ? "good" : "warn"} />
            <MetricCard label="Busy agents" value={busyAgents} sub="Backend availability status" icon={UsersRound} />
            <MetricCard label="Active assignments" value={activeAssignments} sub="Sum of agent active workload" icon={Activity} />
            <MetricCard label="Capacity remaining" value={capacityRemaining} sub="Known remaining slots only" icon={Inbox} tone={capacityRemaining > 0 ? "good" : "warn"} />
          </MetricGrid>

          <section className="panel p-5">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
              <div>
                <h2 className="text-xl font-extrabold">Agent capacity</h2>
                <p className="mt-1 text-sm text-muted">Assignable state, workload, and memberships are shown as returned by the assignments API.</p>
              </div>
              <div className="grid gap-3 sm:grid-cols-[16rem_12rem_auto]">
                <label className="text-sm font-bold">
                  Search
                  <input className="field mt-1 h-10 min-h-0" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name, role, or queue" />
                </label>
                <label className="text-sm font-bold">
                  Availability
                  <select className="field mt-1 h-10 min-h-0" value={availability} onChange={(event) => setAvailability(event.target.value as AvailabilityFilter)}>
                    {FILTERS.map((filter) => <option key={filter.value} value={filter.value}>{filter.label}</option>)}
                  </select>
                </label>
                <button className="button-secondary self-end" type="button" onClick={() => { setSearch(""); setAvailability("all"); }}>Reset</button>
              </div>
            </div>

            {rows.length === 0 ? (
              <div className="mt-5 rounded-2xl border border-dashed border-[var(--border)] bg-[var(--surface-2)] p-6 text-center text-muted">No active support agents yet.</div>
            ) : filteredRows.length === 0 ? (
              <div className="mt-5 rounded-2xl border border-dashed border-[var(--border)] bg-[var(--surface-2)] p-6 text-center text-muted">No agents match these filters.</div>
            ) : (
              <div className="mt-5 overflow-x-auto">
                <table>
                  <thead>
                    <tr>
                      <th>Agent</th>
                      <th>Availability</th>
                      <th>Active work</th>
                      <th>Capacity</th>
                      <th>Queues</th>
                      <th>Assignable</th>
                      <th>Detail</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredRows.map((agent) => {
                      const memberships = activeMemberships(agent);
                      return (
                        <tr key={agent.id}>
                          <td>
                            <div className="flex items-center gap-3">
                              <EmployeeAvatar initials={agent.user_full_name.charAt(0)} name={agent.user_full_name} email="Email unavailable" />
                              <div>
                                <p className="font-bold">{agent.user_full_name}</p>
                                <p className="text-xs text-muted">{formatRole(agent.user_role)}</p>
                              </div>
                            </div>
                          </td>
                          <td><StatusBadge variant={agent.availability_status === "available" ? "default" : agent.availability_status === "busy" ? "warning" : "gray"}>{availabilityLabel(agent)}</StatusBadge></td>
                          <td>{agent.active_workload}</td>
                          <td>
                            <p className="font-bold">{capacityLabel(agent)}</p>
                            <p className="text-xs text-muted">{remainingLabel(agent)} remaining</p>
                          </td>
                          <td>
                            {memberships.length > 0 ? (
                              <div className="flex flex-wrap gap-1.5">
                                {memberships.map((membership) => (
                                  <span key={membership.id} className="rounded-full border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1 text-xs font-bold">
                                    {humanize(membership.queue_name)}
                                  </span>
                                ))}
                              </div>
                            ) : (
                              <span className="text-muted">No queue memberships</span>
                            )}
                          </td>
                          <td>{agent.user_is_active && agent.is_assignable ? "Assignable" : "Not assignable"}</td>
                          <td><button className="button-secondary" type="button" aria-label={`View ${agent.user_full_name} workforce detail`} onClick={() => setSelectedAgent(agent)}>View</button></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="panel p-5">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-xl font-extrabold">Team administration stays separate</h2>
                <p className="mt-1 text-sm text-muted">Use Employees for identity, invitations, and staff records. Use Workforce for current operations.</p>
              </div>
              <Link href="/dashboard/employees" className="button-secondary w-fit">Open Employees</Link>
            </div>
          </section>
        </div>
      )}

      {selectedAgent && <AgentDetailDrawer agent={selectedAgent} onClose={() => setSelectedAgent(null)} />}
    </>
  );
}

function AgentDetailDrawer({ agent, onClose }: { agent: SupportAgentProfile; onClose: () => void }) {
  const memberships = activeMemberships(agent);
  return (
    <div className="fixed inset-0 z-50 bg-black/40" onClick={onClose}>
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={`${agent.user_full_name} workforce detail`}
        className="ml-auto flex h-full w-full max-w-xl flex-col overflow-y-auto bg-[var(--surface)] p-5 shadow-2xl"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-[var(--border)] pb-4">
          <div className="flex items-center gap-3">
            <EmployeeAvatar initials={agent.user_full_name.charAt(0)} name={agent.user_full_name} email="Email unavailable" />
            <div>
              <h2 className="text-xl font-extrabold">{agent.user_full_name}</h2>
              <p className="text-sm text-muted">{formatRole(agent.user_role)}</p>
            </div>
          </div>
          <button className="button-secondary" type="button" onClick={onClose}>Close</button>
        </div>
        <dl className="grid gap-3 py-5 sm:grid-cols-2">
          <MiniMetric label="Availability" value={availabilityLabel(agent)} />
          <MiniMetric label="Assignable" value={agent.user_is_active && agent.is_assignable ? "Yes" : "No"} />
          <MiniMetric label="Current assignments" value={agent.active_workload} />
          <MiniMetric label="Capacity" value={capacityLabel(agent)} />
          <MiniMetric label="Remaining slots" value={remainingLabel(agent)} />
          <MiniMetric label="Current shift" value={agent.current_shift_started_at ? "Started" : "Not started"} />
        </dl>
        <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface-2)] p-4">
          <h3 className="font-bold">Queue coverage</h3>
          {memberships.length === 0 ? (
            <p className="mt-2 text-sm text-muted">No active queue memberships.</p>
          ) : (
            <div className="mt-3 grid gap-2">
              {memberships.map((membership) => (
                <div key={membership.id} className="rounded-xl bg-[var(--surface)] p-3 text-sm">
                  <p className="font-bold">{humanize(membership.queue_name)}</p>
                  <p className="text-muted">{humanize(membership.responsibility_type)} · {humanize(membership.skill_level)}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </aside>
    </div>
  );
}

function MiniMetric({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="rounded-2xl bg-[var(--surface-2)] p-4">
      <dt className="text-xs font-bold uppercase text-muted">{label}</dt>
      <dd className="mt-1 font-bold">{value}</dd>
    </div>
  );
}
