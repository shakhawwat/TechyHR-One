"use client";

import React, { useDeferredValue, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { EmployeeAvatar } from "@/components/ui/employee-avatar";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { useEmployees } from "@/hooks/use-employees";
import { useQueues } from "@/hooks/use-queues";
import { useStaffInvitations } from "@/hooks/use-staff-invitations";
import { apiRequest } from "@/lib/api/client";
import { updateEmployee } from "@/lib/api/employees";
import {
  createStaffInvitation,
  resendStaffInvitation,
  revokeStaffInvitation,
  type StaffInvitationCreateRequest,
} from "@/lib/api/staff-invitations";
import { formatRole } from "@/lib/presentation/role-labels";
import { useAuth } from "@/providers/auth-provider";
import type { Employee, StaffInvitation, SupportAgentProfile, SupportQueue, TenantRole } from "@/types/domain";

const STAFF_ROLES: TenantRole[] = ["support_agent", "supervisor", "administrator"];
const SKILL_LEVELS = ["trainee", "standard", "senior", "specialist"] as const;
const RESPONSIBILITIES = ["primary", "secondary", "fallback"] as const;
const AVAILABILITY = ["offline", "available", "busy", "away"] as const;
const EMPLOYEE_PAGE_SIZE = 50;

type RecentInvitationLink = {
  url: string;
  email: string;
  role: TenantRole;
  deliveryStatus: string;
  deliveryError?: string | null;
  renewed: boolean;
};

type InviteForm = {
  email: string;
  role: TenantRole;
  queue_id: string;
  skill_level: (typeof SKILL_LEVELS)[number];
  responsibility_type: (typeof RESPONSIBILITIES)[number];
  max_active_assignments: string;
};

type ManageForm = {
  role: TenantRole;
  is_active: boolean;
  availability_status: (typeof AVAILABILITY)[number];
  is_assignable: boolean;
  max_active_assignments: string;
  queue_id: string;
  skill_level: (typeof SKILL_LEVELS)[number];
  responsibility_type: (typeof RESPONSIBILITIES)[number];
};

export default function EmployeesPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, role } = useAuth();
  const effectiveRole = role ?? user?.role;
  const isSupervisorOrAdmin = effectiveRole === "supervisor" || effectiveRole === "administrator";
  const isAdmin = effectiveRole === "administrator";

  React.useEffect(() => {
    if (effectiveRole === "support_agent" && router) {
      router.replace("/dashboard/tickets?notice=employee_access_restricted");
    }
  }, [effectiveRole, router]);

  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const deferredSearch = useDeferredValue(search.trim());
  const employees = useEmployees({
    enabled: isSupervisorOrAdmin,
    page,
    pageSize: EMPLOYEE_PAGE_SIZE,
    search: deferredSearch,
  });
  const invitations = useStaffInvitations({ enabled: isSupervisorOrAdmin });
  const queues = useQueues({ enabled: isSupervisorOrAdmin });
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteInitialEmail, setInviteInitialEmail] = useState("");
  const [manageEmployee, setManageEmployee] = useState<Employee | null>(null);
  const [recentInviteLink, setRecentInviteLink] = useState<RecentInvitationLink | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refreshAll = () => {
    employees.refetch();
    invitations.refetch();
    queues.refetch();
  };

  const employeeRows = employees.data?.employees ?? [];
  const totalEmployees = employees.data?.total ?? employeeRows.length;
  const totalPages = employees.data?.total_pages ?? 1;

  const createInvite = useMutation({
    mutationFn: createStaffInvitation,
    onSuccess: (result) => {
      setRecentInviteLink({
        url: result.invitation_url,
        email: result.invitation.invited_email,
        role: result.invitation.intended_role,
        deliveryStatus: result.delivery_status,
        deliveryError: result.delivery_error,
        renewed: false,
      });
      setInviteOpen(false);
      setInviteInitialEmail("");
      queryClient.invalidateQueries({ queryKey: ["staff-invitations"] });
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Invitation failed."),
  });

  const resendInvite = useMutation({
    mutationFn: (invitationId: string) => resendStaffInvitation(invitationId),
    onSuccess: (result) => {
      setRecentInviteLink({
        url: result.invitation_url,
        email: result.invitation.invited_email,
        role: result.invitation.intended_role,
        deliveryStatus: result.delivery_status,
        deliveryError: result.delivery_error,
        renewed: true,
      });
      queryClient.invalidateQueries({ queryKey: ["staff-invitations"] });
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Invitation resend failed."),
  });

  const revokeInvite = useMutation({
    mutationFn: revokeStaffInvitation,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["staff-invitations"] }),
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Invitation revoke failed."),
  });

  return (
    <>
      <PageHeader
        eyebrow="Support Team Directory"
        title="Support Team"
        description="Invite employees, manage tenant-local roles, and configure support-agent queues and capacity."
        onRefresh={refreshAll}
        actions={isSupervisorOrAdmin ? (
          <div className="flex flex-wrap items-center gap-2">
            <Link href="/dashboard/workforce" className="secondary-btn">Open Workforce</Link>
            <button
              className="primary-btn"
              disabled={queues.isLoading}
              title={
                queues.isLoading
                    ? "Queue metadata is still loading."
                    : "Invite a staff member."
              }
              onClick={() => {
                setError(null);
                setRecentInviteLink(null);
                setInviteInitialEmail("");
                setInviteOpen(true);
              }}
            >
              + Invite employee
            </button>
          </div>
        ) : undefined}
      />

      {recentInviteLink && (
        <section className="panel mb-4 border-accent/40">
          <div className="panel-body flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
            <div>
              <p className="font-semibold">
                {recentInviteLink.renewed ? "Invitation renewed." : "Invitation created."}
              </p>
              <p className="text-sm text-muted">
                {recentInviteLink.email} · {formatRole(recentInviteLink.role)}
              </p>
              <p className="mt-2 text-sm">
                Delivery: <strong>{deliveryLabel(recentInviteLink.deliveryStatus)}</strong>
              </p>
              {recentInviteLink.renewed && (
                <p className="mt-1 text-sm text-muted">A new invitation link was created. The previous link can no longer be used.</p>
              )}
              {recentInviteLink.deliveryStatus === "copy_link" && (
                <p className="mt-1 text-sm text-muted">Email delivery is not configured. Share this secure link with the employee.</p>
              )}
              {recentInviteLink.deliveryStatus === "failed" && (
                <p className="mt-1 text-sm text-red-700 dark:text-red-200">
                  Email delivery failed. The manual invitation link still works.
                  {recentInviteLink.deliveryError ? ` ${recentInviteLink.deliveryError}` : ""}
                </p>
              )}
            </div>
            <button className="secondary-btn" onClick={() => navigator.clipboard?.writeText(recentInviteLink.url)}>
              {recentInviteLink.renewed ? "Copy new invitation link" : "Copy invitation link"}
            </button>
          </div>
        </section>
      )}

      {error && (
        <div role="alert" className="mb-4 rounded-xl bg-red-50 p-4 text-sm text-red-800 dark:bg-red-950 dark:text-red-200">
          {error}
        </div>
      )}

      <div className="mb-4">
        <input
          type="search"
          className="field max-w-sm"
          placeholder="Search employees..."
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(1);
          }}
        />
      </div>

      <section className="panel">
        <div className="panel-body">
          {!isSupervisorOrAdmin ? (
            <ErrorState title="Forbidden" detail="Viewing the employee directory requires a Supervisor or Administrator role." />
          ) : employees.isLoading ? (
            <LoadingSkeleton rows={5} />
          ) : employees.isError ? (
            <ErrorState retry={() => employees.refetch()} detail="Employee directory data must load from /employees." />
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Employee</th>
                    <th>Tenant role</th>
                    <th>Status</th>
                    <th>Primary specialty</th>
                    <th>Availability</th>
                    <th>Active conversations</th>
                    <th>Capacity</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {employeeRows.map((employee) => (
                    <EmployeeRow
                      key={employee.membership_id}
                      employee={employee}
                      canManage={isAdmin}
                      onManage={() => setManageEmployee(employee)}
                    />
                  ))}
                  {employeeRows.length === 0 && (
                    <tr>
                      <td colSpan={8} className="text-center text-muted py-8">No employees found.</td>
                    </tr>
                  )}
                </tbody>
              </table>
              <div className="mt-4 flex flex-col gap-3 border-t border-border/60 pt-4 text-sm text-muted md:flex-row md:items-center md:justify-between">
                <span>
                  Showing {employeeRows.length} of {totalEmployees} employees
                  {deferredSearch ? ` matching “${deferredSearch}”` : ""}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    className="secondary-btn text-xs px-2 py-1"
                    disabled={page <= 1 || employees.isFetching}
                    onClick={() => setPage((current) => Math.max(1, current - 1))}
                  >
                    Previous
                  </button>
                  <span className="text-xs">
                    Page {employees.data?.page ?? page} of {totalPages}
                  </span>
                  <button
                    className="secondary-btn text-xs px-2 py-1"
                    disabled={page >= totalPages || employees.isFetching}
                    onClick={() => setPage((current) => Math.min(totalPages, current + 1))}
                  >
                    Next
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </section>

      {isSupervisorOrAdmin && (
        <section className="panel mt-6">
          <div className="panel-body">
            <div className="mb-4">
              <h3 className="text-lg font-semibold">Invitation status</h3>
              <p className="text-sm text-muted">Tenant-scoped invitation history and retry controls.</p>
            </div>
            {invitations.isLoading ? (
              <LoadingSkeleton rows={2} />
            ) : invitations.isError ? (
              <ErrorState
                retry={() => invitations.refetch()}
                detail="Invitation history is temporarily unavailable. The employee directory can still be used."
              />
            ) : (
              <InvitationTable
                invitations={invitations.data ?? []}
                currentRole={effectiveRole}
                onResend={(id) => resendInvite.mutate(id)}
                onRevoke={(id) => revokeInvite.mutate(id)}
                onReinvite={(email) => {
                  setInviteInitialEmail(email);
                  setRecentInviteLink(null);
                  setInviteOpen(true);
                }}
                onViewEmployee={(email) => {
                  setSearch(email);
                  setPage(1);
                  globalThis.scrollTo?.({ top: 0, behavior: "smooth" });
                }}
                busy={resendInvite.isPending || revokeInvite.isPending}
              />
            )}
          </div>
        </section>
      )}

      {inviteOpen && (
        <InviteDialog
          queues={queues.data ?? []}
          isAdmin={isAdmin}
          initialEmail={inviteInitialEmail}
          isPending={createInvite.isPending}
          onCancel={() => {
            setInviteOpen(false);
            setInviteInitialEmail("");
          }}
          onSubmit={(payload) => createInvite.mutate(payload)}
        />
      )}

      {manageEmployee && (
        <ManageDialog
          employee={manageEmployee}
          queues={queues.data ?? []}
          onCancel={() => setManageEmployee(null)}
          onSaved={() => {
            setManageEmployee(null);
            queryClient.invalidateQueries({ queryKey: ["employees"] });
            queryClient.invalidateQueries({ queryKey: ["assignments", "agents"] });
          }}
          onError={setError}
        />
      )}
    </>
  );
}

function EmployeeRow({ employee, canManage, onManage }: { employee: Employee; canManage: boolean; onManage: () => void }) {
  const agent = employee.support_agent_profile;
  const primary = agent?.queue_memberships.find((membership) => membership.is_active && membership.responsibility_type === "primary");

  return (
    <tr>
      <td>
        <EmployeeAvatar initials={employee.full_name.charAt(0)} name={employee.full_name} email={employee.email} />
      </td>
      <td className="text-muted">{formatRole(employee.role)}</td>
      <td><span className="pill" data-tone={employee.is_active ? "good" : "neutral"}>{employee.is_active ? "Active" : "Inactive"}</span></td>
      <td>{primary?.queue_name ?? <span className="text-muted text-sm">—</span>}</td>
      <td>
        {agent ? (
          <span className="pill" data-tone={agent.availability_status === "available" ? "good" : "neutral"}>{agent.availability_status}</span>
        ) : (
          <span className="text-muted text-sm">Not an agent</span>
        )}
      </td>
      <td>{agent?.active_workload ?? "—"}</td>
      <td>{agent ? (agent.max_active_assignments != null ? `${agent.max_active_assignments} max` : "Unlimited") : "—"}</td>
      <td>
        <button
          className="secondary-btn text-xs px-2 py-1"
          disabled={!canManage}
          title={canManage ? "Manage this tenant membership." : "Employee management requires an Administrator role."}
          onClick={onManage}
        >
          Manage
        </button>
      </td>
    </tr>
  );
}

function InvitationTable({
  invitations,
  currentRole,
  onResend,
  onRevoke,
  onReinvite,
  onViewEmployee,
  busy,
}: {
  invitations: StaffInvitation[];
  currentRole: TenantRole | undefined;
  onResend: (id: string) => void;
  onRevoke: (id: string) => void;
  onReinvite: (email: string) => void;
  onViewEmployee: (email: string) => void;
  busy: boolean;
}) {
  if (invitations.length === 0) return <p className="text-sm text-muted">No staff invitations yet.</p>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Email</th>
            <th>Role</th>
            <th>Status</th>
            <th>Delivery</th>
            <th>Created</th>
            <th>Expires</th>
            <th>Accepted</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {invitations.map((invitation) => {
            const canResendState = invitation.status === "pending" || invitation.status === "expired";
            const canRevokeState = invitation.status === "pending";
            const canActOnInvitation = currentRole === "administrator"
              || (currentRole === "supervisor" && invitation.intended_role === "support_agent");
            return (
              <tr key={invitation.id}>
                <td>{invitation.invited_email}</td>
                <td>{formatRole(invitation.intended_role)}</td>
                <td><span className="pill" data-tone={invitation.status === "accepted" ? "good" : "neutral"}>{statusLabel(invitation.status)}</span></td>
                <td title={invitation.delivery_error ?? undefined}>{deliveryLabel(invitation.delivery_status)}</td>
                <td>{formatDate(invitation.created_at)}</td>
                <td>{formatDate(invitation.expires_at)}</td>
                <td>{invitation.accepted_at ? formatDate(invitation.accepted_at) : "—"}</td>
                <td className="flex gap-2">
                  {invitation.status === "accepted" ? (
                    <button className="secondary-btn text-xs px-2 py-1" onClick={() => onViewEmployee(invitation.invited_email)}>View employee</button>
                  ) : invitation.status === "revoked" ? (
                    <button className="secondary-btn text-xs px-2 py-1" disabled={!canActOnInvitation || busy} onClick={() => onReinvite(invitation.invited_email)}>Reinvite</button>
                  ) : (
                    <>
                      <button className="secondary-btn text-xs px-2 py-1" disabled={!canActOnInvitation || !canResendState || busy} onClick={() => onResend(invitation.id)}>
                        {invitation.status === "expired" ? "Send new link" : "Resend"}
                      </button>
                      <button className="secondary-btn text-xs px-2 py-1" disabled={!canActOnInvitation || !canRevokeState || busy} onClick={() => onRevoke(invitation.id)}>Revoke</button>
                    </>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function InviteDialog({
  queues,
  isAdmin,
  initialEmail,
  isPending,
  onCancel,
  onSubmit,
}: {
  queues: SupportQueue[];
  isAdmin: boolean;
  initialEmail: string;
  isPending: boolean;
  onCancel: () => void;
  onSubmit: (payload: StaffInvitationCreateRequest) => void;
}) {
  const [form, setForm] = useState<InviteForm>({
    email: initialEmail,
    role: "support_agent",
    queue_id: "",
    skill_level: "standard",
    responsibility_type: "primary",
    max_active_assignments: "10",
  });
  const allowedRoles = isAdmin ? STAFF_ROLES : (["support_agent"] as TenantRole[]);
  const parsedCapacity = form.max_active_assignments ? Number(form.max_active_assignments) : null;
  const canSubmit = form.email.includes("@") && allowedRoles.includes(form.role);
  const selectedQueueId = form.queue_id || queues[0]?.id || "";

  return (
    <Dialog title="Invite employee" onCancel={onCancel}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (!canSubmit) return;
          const queueMemberships = form.role === "support_agent" && selectedQueueId
            ? [{ queue_id: selectedQueueId, skill_level: form.skill_level, responsibility_type: form.responsibility_type, is_active: true }]
            : [];
          onSubmit({
            email: form.email,
            role: form.role,
            expires_in_hours: 72,
            support_agent: form.role === "support_agent"
              ? {
                  availability_status: "offline",
                  is_assignable: true,
                  max_active_assignments: parsedCapacity && parsedCapacity > 0 ? parsedCapacity : null,
                  queue_memberships: queueMemberships,
                }
              : null,
          });
        }}
      >
        <label className="block text-sm font-medium">
          Email
          <input className="field mt-1 w-full" type="email" required value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} />
        </label>
        <label className="block text-sm font-medium">
          Role
          <select className="field mt-1 w-full" value={form.role} onChange={(event) => setForm({ ...form, role: event.target.value as TenantRole })}>
            {allowedRoles.map((role) => <option key={role} value={role}>{formatRole(role)}</option>)}
          </select>
        </label>
        {form.role === "support_agent" && (
          <details className="rounded-xl border border-border p-4" open>
            <summary className="cursor-pointer font-semibold">Advanced setup</summary>
            <p className="mt-1 text-xs text-muted">Defaults are safe for a standard Support Agent invitation.</p>
            <div className="mt-4 grid gap-3 md:grid-cols-2">
            <label className="block text-sm font-medium">
              Queue
              <select className="field mt-1 w-full" value={selectedQueueId} onChange={(event) => setForm({ ...form, queue_id: event.target.value })}>
                <option value="">No initial queue</option>
                {queues.map((queue) => <option key={queue.id} value={queue.id}>{queue.display_name ?? queue.name}</option>)}
              </select>
            </label>
            <label className="block text-sm font-medium">
              Capacity
              <input className="field mt-1 w-full" type="number" min={1} value={form.max_active_assignments} onChange={(event) => setForm({ ...form, max_active_assignments: event.target.value })} />
            </label>
            <label className="block text-sm font-medium">
              Skill level
              <select className="field mt-1 w-full" value={form.skill_level} onChange={(event) => setForm({ ...form, skill_level: event.target.value as InviteForm["skill_level"] })}>
                {SKILL_LEVELS.map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>
            <label className="block text-sm font-medium">
              Responsibility
              <select className="field mt-1 w-full" value={form.responsibility_type} onChange={(event) => setForm({ ...form, responsibility_type: event.target.value as InviteForm["responsibility_type"] })}>
                {RESPONSIBILITIES.map((item) => <option key={item} value={item}>{labelEnum(item)}</option>)}
              </select>
            </label>
            </div>
          </details>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" className="secondary-btn" onClick={onCancel}>Cancel</button>
          <button type="submit" className="primary-btn" disabled={!canSubmit || isPending}>{isPending ? "Creating..." : "Create invitation"}</button>
        </div>
      </form>
    </Dialog>
  );
}

function deliveryLabel(status: string) {
  return {
    copy_link: "Manual link",
    sent: "Email sent",
    email_sent: "Email sent",
    failed: "Delivery failed",
    not_attempted: "Not sent",
  }[status] ?? labelEnum(status);
}

function statusLabel(status: string) {
  return labelEnum(status);
}

function labelEnum(value: string) {
  return value.replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function ManageDialog({
  employee,
  queues,
  onCancel,
  onSaved,
  onError,
}: {
  employee: Employee;
  queues: SupportQueue[];
  onCancel: () => void;
  onSaved: () => void;
  onError: (message: string) => void;
}) {
  const [form, setForm] = useState<ManageForm>({
    role: employee.role,
    is_active: employee.is_active,
    availability_status: (employee.support_agent_profile?.availability_status as ManageForm["availability_status"]) ?? "offline",
    is_assignable: employee.support_agent_profile?.is_assignable ?? true,
    max_active_assignments: String(employee.support_agent_profile?.max_active_assignments ?? 10),
    queue_id: "",
    skill_level: "standard",
    responsibility_type: "secondary",
  });
  const [busy, setBusy] = useState(false);
  const profile = employee.support_agent_profile;
  const existingQueueIds = new Set(profile?.queue_memberships.filter((item) => item.is_active).map((item) => item.queue_id) ?? []);

  async function save() {
    setBusy(true);
    try {
      const updated = await updateEmployee(employee.membership_id, { role: form.role, is_active: form.is_active });
      const currentProfile = updated.support_agent_profile ?? profile;
      if (currentProfile && form.role === "support_agent" && form.is_active) {
        await apiRequest<SupportAgentProfile>(`/assignments/agents/${currentProfile.id}`, {
          method: "PATCH",
          body: {
            availability_status: form.availability_status,
            is_assignable: form.is_assignable,
            max_active_assignments: Number(form.max_active_assignments) > 0 ? Number(form.max_active_assignments) : null,
          },
        });
        if (form.queue_id && !existingQueueIds.has(form.queue_id)) {
          await apiRequest(`/assignments/agents/${currentProfile.id}/queues`, {
            method: "POST",
            body: {
              queue_id: form.queue_id,
              skill_level: form.skill_level,
              responsibility_type: form.responsibility_type,
              is_active: true,
            },
          });
        }
      }
      onSaved();
    } catch (cause) {
      onError(cause instanceof Error ? cause.message : "Employee update failed.");
    } finally {
      setBusy(false);
    }
  }

  async function removeQueue(queueId: string) {
    if (!profile) return;
    setBusy(true);
    try {
      await apiRequest(`/assignments/agents/${profile.id}/queues/${queueId}`, { method: "DELETE" });
      onSaved();
    } catch (cause) {
      onError(cause instanceof Error ? cause.message : "Queue removal failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog title={`Manage ${employee.full_name}`} onCancel={onCancel}>
      <div className="space-y-4">
        <div className="grid gap-3 md:grid-cols-2">
          <label className="block text-sm font-medium">
            Tenant role
            <select className="field mt-1 w-full" value={form.role} onChange={(event) => setForm({ ...form, role: event.target.value as TenantRole })}>
              {STAFF_ROLES.map((role) => <option key={role} value={role}>{formatRole(role)}</option>)}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm font-medium pt-8">
            <input type="checkbox" checked={form.is_active} onChange={(event) => setForm({ ...form, is_active: event.target.checked })} />
            Active in this tenant
          </label>
        </div>
        {form.role === "support_agent" && (
          <div className="space-y-4 rounded-xl border border-border/60 p-4">
            <div className="grid gap-3 md:grid-cols-3">
              <label className="block text-sm font-medium">
                Availability
                <select className="field mt-1 w-full" value={form.availability_status} onChange={(event) => setForm({ ...form, availability_status: event.target.value as ManageForm["availability_status"] })}>
                  {AVAILABILITY.map((item) => <option key={item} value={item}>{item}</option>)}
                </select>
              </label>
              <label className="block text-sm font-medium">
                Capacity
                <input className="field mt-1 w-full" type="number" min={1} value={form.max_active_assignments} onChange={(event) => setForm({ ...form, max_active_assignments: event.target.value })} />
              </label>
              <label className="flex items-center gap-2 text-sm font-medium pt-8">
                <input type="checkbox" checked={form.is_assignable} onChange={(event) => setForm({ ...form, is_assignable: event.target.checked })} />
                Assignable
              </label>
            </div>
            <div>
              <p className="mb-2 text-sm font-medium">Queue memberships</p>
              <div className="space-y-2">
                {(profile?.queue_memberships.filter((item) => item.is_active) ?? []).map((membership) => (
                  <div key={membership.queue_id} className="flex items-center justify-between rounded-lg border border-border/60 p-2 text-sm">
                    <span>{membership.queue_name ?? membership.queue_id} · {membership.responsibility_type} · {membership.skill_level}</span>
                    <button className="secondary-btn text-xs px-2 py-1" disabled={busy} onClick={() => removeQueue(membership.queue_id)}>Remove</button>
                  </div>
                ))}
                {!profile?.queue_memberships.some((item) => item.is_active) && <p className="text-sm text-muted">No active queues assigned.</p>}
              </div>
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              <label className="block text-sm font-medium">
                Add queue
                <select className="field mt-1 w-full" value={form.queue_id} onChange={(event) => setForm({ ...form, queue_id: event.target.value })}>
                  <option value="">Select queue</option>
                  {queues.filter((queue) => !existingQueueIds.has(queue.id)).map((queue) => (
                    <option key={queue.id} value={queue.id}>{queue.display_name ?? queue.name}</option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium">
                Skill
                <select className="field mt-1 w-full" value={form.skill_level} onChange={(event) => setForm({ ...form, skill_level: event.target.value as ManageForm["skill_level"] })}>
                  {SKILL_LEVELS.map((item) => <option key={item} value={item}>{item}</option>)}
                </select>
              </label>
              <label className="block text-sm font-medium">
                Responsibility
                <select className="field mt-1 w-full" value={form.responsibility_type} onChange={(event) => setForm({ ...form, responsibility_type: event.target.value as ManageForm["responsibility_type"] })}>
                  {RESPONSIBILITIES.map((item) => <option key={item} value={item}>{item}</option>)}
                </select>
              </label>
            </div>
          </div>
        )}
        <div className="flex justify-end gap-2">
          <button className="secondary-btn" onClick={onCancel}>Cancel</button>
          <button className="primary-btn" disabled={busy} onClick={save}>{busy ? "Saving..." : "Save changes"}</button>
        </div>
      </div>
    </Dialog>
  );
}

function Dialog({ title, children, onCancel }: { title: string; children: React.ReactNode; onCancel: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl border border-border bg-surface p-6 shadow-xl">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-xl font-semibold">{title}</h2>
          <button className="secondary-btn text-xs px-2 py-1" onClick={onCancel}>Close</button>
        </div>
        {children}
      </div>
    </div>
  );
}

function formatDate(value: string) {
  return new Date(value).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}
