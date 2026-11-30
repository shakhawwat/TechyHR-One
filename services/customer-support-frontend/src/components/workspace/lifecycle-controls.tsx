"use client";

import { AlertTriangle, CheckCircle2, Clock, XCircle } from "lucide-react";
import type { AllowedActions, SLASummary, WorkspaceRead } from "@/types/domain";
import { humanize } from "@/lib/utils";

// ---------------------------------------------------------------------------
// SLA indicator
// ---------------------------------------------------------------------------

interface SLAIndicatorProps {
  sla: SLASummary | undefined;
}

export function SLAIndicator({ sla }: SLAIndicatorProps) {
  if (!sla || !sla.sla_minutes) return null;

  const icon = sla.is_breached ? (
    <XCircle size={15} className="text-[var(--danger)]" />
  ) : sla.is_warning ? (
    <AlertTriangle size={15} className="text-[var(--warning)]" />
  ) : (
    <CheckCircle2 size={15} className="text-emerald-500" />
  );

  const label = sla.is_breached
    ? "SLA breached"
    : sla.is_warning
      ? "SLA warning"
      : "SLA healthy";

  const tone = sla.is_breached
    ? "border-l-[var(--danger)]"
    : sla.is_warning
      ? "border-l-[var(--warning)]"
      : "border-l-emerald-500";

  return (
    <div
      className={`flex items-center gap-2 rounded-lg border border-[var(--border)] border-l-4 p-3 text-sm ${tone}`}
      aria-label={`SLA status: ${label}`}
    >
      {icon}
      <div>
        <p className="font-semibold leading-none">{label}</p>
        <p className="mt-0.5 text-xs text-muted">
          {sla.sla_minutes} min SLA
          {sla.due_at && ` · due ${new Date(sla.due_at).toLocaleString()}`}
        </p>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Lifecycle action badges (read-only state display)
// ---------------------------------------------------------------------------

interface LifecycleStatusProps {
  ticket: WorkspaceRead["ticket"];
}

export function LifecycleStatus({ ticket }: LifecycleStatusProps) {
  const rows = [
    { label: "Status", value: humanize(ticket.status) },
    { label: "Priority", value: humanize(ticket.priority) },
    { label: "Category", value: humanize(ticket.category) },
    ticket.resolved_at && { label: "Resolved", value: new Date(ticket.resolved_at).toLocaleString() },
    ticket.closed_at && { label: "Closed", value: new Date(ticket.closed_at).toLocaleString() },
    ticket.reopened_at && { label: "Reopened", value: new Date(ticket.reopened_at).toLocaleString() },
    ticket.resolution_code && { label: "Resolution code", value: ticket.resolution_code },
    ticket.last_status_changed_at && {
      label: "Last change",
      value: new Date(ticket.last_status_changed_at).toLocaleString(),
    },
  ].filter(Boolean) as { label: string; value: string }[];

  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
      {rows.map(({ label, value }) => (
        <div key={label} className="contents">
          <dt className="font-medium text-muted">
            {label}
          </dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

// ---------------------------------------------------------------------------
// Allowed actions summary panel
// ---------------------------------------------------------------------------

interface AllowedActionsPanelProps {
  actions: AllowedActions;
}

const ACTION_LABELS: Array<{ key: keyof AllowedActions; label: string }> = [
  { key: "can_assign", label: "Assign" },
  { key: "can_reassign", label: "Reassign" },
  { key: "can_unassign", label: "Unassign" },
  { key: "can_add_internal_note", label: "Add note" },
  { key: "can_edit_own_note", label: "Edit own note" },
  { key: "can_triage", label: "Triage" },
  { key: "can_start_work", label: "Start work" },
  { key: "can_wait_for_customer", label: "Wait for customer" },
  { key: "can_wait_for_approval", label: "Wait for approval" },
  { key: "can_resolve", label: "Resolve" },
  { key: "can_close", label: "Close" },
  { key: "can_reopen", label: "Reopen" },
  { key: "can_send_response", label: "Send response" },
];

export function AllowedActionsPanel({ actions }: AllowedActionsPanelProps) {
  const enabled = ACTION_LABELS.filter((a) => actions[a.key] === true);
  const blocked = ACTION_LABELS.filter((a) => actions[a.key] === false);

  return (
    <div className="space-y-2 text-sm">
      {enabled.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {enabled.map(({ key, label }) => (
            <span
              key={key}
              className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-semibold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
            >
              <CheckCircle2 size={11} /> {label}
            </span>
          ))}
        </div>
      )}
      {blocked.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {blocked.map(({ key, label }) => (
            <span
              key={key}
              className="inline-flex items-center gap-1 rounded-full bg-[var(--surface-2)] px-2.5 py-1 text-xs text-muted"
            >
              <Clock size={11} /> {label}
            </span>
          ))}
        </div>
      )}
      {!actions.can_send_response && (
        <p className="text-xs text-muted">
          <AlertTriangle size={11} className="mr-1 inline" />
          {actions.send_block_reason}
        </p>
      )}
    </div>
  );
}
