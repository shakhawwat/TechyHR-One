"use client";

import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import { z } from "zod";
import { Timeline } from "@/components/trace/timeline";
import { JsonViewer } from "@/components/ui/json-viewer";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import {
  ApprovalBadge,
  PriorityBadge,
  StatusBadge,
} from "@/components/ui/status-badge";
import { useToast } from "@/components/ui/toast";
import { normalizeApprovalActionType } from "@/lib/approval-actions";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { formatDate, humanize } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import { useQueues } from "@/hooks/use-queues";
import type {
  AgentWorkload,
  Approval,
  AssignmentPreview,
  SupportContext,
  Ticket,
  TicketAssignment,
  TicketAssignmentEvent,
  TicketTimeline,
} from "@/types/domain";

const uuidSchema = z.string().uuid();

function approvalErrorMessage(error: Error) {
  if (!isApiError(error)) return "Approval request could not be loaded.";
  if (error.status === 400 || error.status === 422) {
    return "Invalid approval identifier.";
  }
  if (error.status === 403) {
    return "You do not have permission to view this approval.";
  }
  if (error.status === 404) return "Approval request not found.";
  return "Approval request could not be loaded.";
}

function assignmentErrorMessage(error: Error) {
  if (!isApiError(error)) return "The assignment update failed.";
  if (error.status === 403) {
    return "Your account is not allowed to change ticket assignments.";
  }
  if (error.status === 404) {
    return "The ticket assignment record is no longer available.";
  }
  if (error.status === 409 || error.status === 422) return error.message;
  return "The assignment update failed.";
}

export default function TicketDetailPage() {
  const { user, role } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const { ticketId } = useParams<{ ticketId: string }>();
  const routeId = decodeURIComponent(ticketId);
  const routeIsUuid = uuidSchema.safeParse(routeId).success;
  const [assignmentMode, setAssignmentMode] = useState<
    "assign" | "reassign" | "unassign" | null
  >(null);
  const [selectedQueueId, setSelectedQueueId] = useState("");
  const [selectedAgentProfileId, setSelectedAgentProfileId] = useState("");
  const [assignmentReason, setAssignmentReason] = useState("");

  const ticket = useQuery({
    queryKey: ["ticket", routeId],
    queryFn: () =>
      apiRequest<Ticket>(
        routeIsUuid ? `/tickets/${routeId}` : `/tickets/by-number/${routeId}`,
      ),
    staleTime: 15_000,
  });
  const resolvedTicketId = ticket.data?.id;

  const timeline = useQuery({
    queryKey: ["ticket-timeline", resolvedTicketId],
    queryFn: () =>
      apiRequest<TicketTimeline>(`/traces/tickets/${resolvedTicketId}`),
    enabled: Boolean(resolvedTicketId),
    staleTime: 20_000,
  });
  const context = useQuery({
    queryKey: ["ticket-context", resolvedTicketId],
    queryFn: () =>
      apiRequest<SupportContext>(
        `/memory/tickets/${resolvedTicketId}/context`,
      ),
    enabled: Boolean(resolvedTicketId),
    staleTime: 30_000,
  });
  const approvalId = context.data?.approval_state?.approval_request_id;
  const validApprovalId =
    typeof approvalId === "string" &&
    uuidSchema.safeParse(approvalId).success
      ? approvalId
      : null;
  const approval = useQuery({
    queryKey: ["approval", validApprovalId],
    queryFn: () => apiRequest<Approval>(`/ai/approvals/${validApprovalId}`),
    enabled: Boolean(validApprovalId),
    staleTime: 20_000,
  });
  const assignment = useQuery({
    queryKey: ["ticket-assignment", resolvedTicketId],
    queryFn: async () => {
      try {
        return await apiRequest<TicketAssignment>(
          `/assignments/tickets/${resolvedTicketId}`,
        );
      } catch (error) {
        if (isApiError(error) && error.status === 404) return null;
        throw error;
      }
    },
    enabled: Boolean(resolvedTicketId),
    retry: false,
  });
  const assignmentHistory = useQuery({
    queryKey: ["assignment-history", resolvedTicketId],
    queryFn: () =>
      apiRequest<TicketAssignmentEvent[]>(
        `/assignments/tickets/${resolvedTicketId}/history`,
      ),
    enabled: Boolean(resolvedTicketId),
    staleTime: 15_000,
  });

  const supervisor =
    (role ?? user?.role) === "supervisor" || (role ?? user?.role) === "administrator";
  const assignmentControlsEnabled =
    supervisor && resolvedTicketId != null && ticket.data != null;

  const { data: queues = [] } = useQueues({ enabled: assignmentControlsEnabled });

  const preview = useQuery({
    queryKey: ["assignment-preview", resolvedTicketId, selectedQueueId],
    queryFn: () =>
      apiRequest<AssignmentPreview>(
        `/assignments/tickets/${resolvedTicketId}/preview`,
        {
          method: "POST",
          body: { queue_id: selectedQueueId || null },
        },
      ),
    enabled:
      assignmentControlsEnabled &&
      assignmentMode !== null &&
      assignmentMode !== "unassign" &&
      Boolean(resolvedTicketId && selectedQueueId),
    retry: false,
  });

  const effectiveSelectedAgentProfileId =
    selectedAgentProfileId ||
    preview.data?.selected_agent?.agent_profile_id ||
    preview.data?.eligible_agents?.[0]?.agent_profile_id ||
    "";

  const queueWorkload = useQuery({
    queryKey: ["queue-workload", selectedQueueId],
    queryFn: () =>
      apiRequest(`/assignments/queues/${selectedQueueId}/workload`),
    enabled:
      assignmentControlsEnabled &&
      assignmentMode !== null &&
      assignmentMode !== "unassign" &&
      Boolean(selectedQueueId),
    staleTime: 15_000,
  });

  const agentWorkload = useQuery({
    queryKey: ["agent-workload", selectedAgentProfileId],
    queryFn: () =>
      apiRequest<AgentWorkload>(
        `/assignments/agents/${effectiveSelectedAgentProfileId}/workload`,
      ),
    enabled:
      assignmentControlsEnabled &&
      assignmentMode !== null &&
      assignmentMode !== "unassign" &&
      Boolean(effectiveSelectedAgentProfileId),
    staleTime: 15_000,
  });

  const selectedPreviewAgent = useMemo(
    () =>
      preview.data?.eligible_agents?.find(
        (item) =>
          item.agent_profile_id === effectiveSelectedAgentProfileId,
      ) ?? null,
    [effectiveSelectedAgentProfileId, preview.data],
  );

  async function invalidateOperationalQueries() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["ticket"] }),
      queryClient.invalidateQueries({ queryKey: ["tickets"] }),
      queryClient.invalidateQueries({ queryKey: ["ticket-context"] }),
      queryClient.invalidateQueries({ queryKey: ["ticket-timeline"] }),
      queryClient.invalidateQueries({ queryKey: ["ticket-assignment"] }),
      queryClient.invalidateQueries({ queryKey: ["assignment-history"] }),
      queryClient.invalidateQueries({ queryKey: ["assignment-preview"] }),
      queryClient.invalidateQueries({ queryKey: ["queue-workload"] }),
      queryClient.invalidateQueries({ queryKey: ["agent-workload"] }),
      queryClient.invalidateQueries({ queryKey: ["notifications"] }),
      queryClient.invalidateQueries({ queryKey: ["analytics"] }),
      queryClient.invalidateQueries({ queryKey: ["agent-run"] }),
      queryClient.invalidateQueries({ queryKey: ["agent-trace"] }),
      queryClient.invalidateQueries({ queryKey: ["approvals"] }),
      queryClient.invalidateQueries({ queryKey: ["approval"] }),
    ]);
  }

  const assignMutation = useMutation({
    mutationFn: () =>
      apiRequest<TicketAssignment>(
        `/assignments/tickets/${resolvedTicketId}/${assignment.data ? "reassign" : "manual-assign"}`,
        {
          method: "POST",
          body: {
            queue_id: selectedQueueId,
            agent_profile_id: effectiveSelectedAgentProfileId,
            reason: assignmentReason || null,
            override_membership: false,
            override_capacity: false,
          },
        },
      ),
    onSuccess: async () => {
      await invalidateOperationalQueries();
      setAssignmentMode(null);
      setAssignmentReason("");
      toast({
        title: assignment.data ? "Ticket reassigned" : "Ticket assigned",
        detail: "Assignment details and trace history were refreshed.",
      });
    },
  });

  const unassignMutation = useMutation({
    mutationFn: () =>
      apiRequest<TicketAssignment>(
        `/assignments/tickets/${resolvedTicketId}/unassign`,
        {
          method: "POST",
          body: { reason: assignmentReason || null },
        },
      ),
    onSuccess: async () => {
      await invalidateOperationalQueries();
      setAssignmentMode(null);
      setAssignmentReason("");
      setSelectedAgentProfileId("");
      toast({
        title: "Ticket unassigned",
        detail: "Assignment details and trace history were refreshed.",
      });
    },
  });

  if (ticket.isLoading) return <LoadingSkeleton rows={6} />;
  if (ticket.isError) {
    return (
      <ErrorState
        title="Ticket unavailable"
        detail={ticket.error.message}
        retry={() => ticket.refetch()}
      />
    );
  }

  const data = ticket.data!;
  const summaryIsStale = context.data?.freshness?.summary_current === false;
  const normalizedApprovalAction = normalizeApprovalActionType(
    approval.data?.approval_metadata?.action_type,
  );
  const mutationError = assignMutation.error || unassignMutation.error;

  return (
    <>
      <PageHeader
        eyebrow={`Ticket ${data.ticket_number}`}
        title={data.subject}
        description={`Created ${formatDate(data.created_at)} · Customer ${data.customer_id}`}
        actions={
          <div className="flex gap-2">
            <Link
              id="open-workspace-btn"
              href={`/dashboard/tickets/${data.id}/workspace`}
              className="button-secondary flex items-center gap-2 text-sm"
            >
              Open Workspace
            </Link>
            <StatusBadge value={data.status} />
            <PriorityBadge value={data.priority} />
          </div>
        }
      />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-5">
          <section className="panel p-5">
            <h2 className="font-bold">Ticket overview</h2>
            <dl className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {[
                ["Category", data.category],
                [
                  "Assigned agent",
                  assignment.data?.agent_full_name ??
                    data.assigned_to_id ??
                    "Unassigned",
                ],
                ["Last state change", formatDate(data.last_status_changed_at)],
                ["Resolution code", data.resolution_code ?? "—"],
                ["Resolved", formatDate(data.resolved_at)],
                ["Closed", formatDate(data.closed_at)],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-xs font-bold uppercase tracking-wider text-muted">
                    {label}
                  </dt>
                  <dd className="mt-1 break-all text-sm font-semibold">
                    {String(value)}
                  </dd>
                </div>
              ))}
            </dl>
            {data.summary && (
              <p className="mt-5 border-t pt-4 text-sm leading-6 text-muted">
                {data.summary}
              </p>
            )}
          </section>
          <section className="panel p-5">
            <div className="mb-5 flex items-center justify-between">
              <h2 className="font-bold">Chronological timeline</h2>
              {timeline.data && (
                <span className="text-xs text-muted">
                  {timeline.data.total} events
                </span>
              )}
            </div>
            {timeline.isLoading ? (
              <LoadingSkeleton />
            ) : timeline.isError ? (
              <ErrorState
                title="Timeline unavailable"
                detail="The timeline API did not return this section."
                retry={() => timeline.refetch()}
              />
            ) : timeline.data && timeline.data.events.length === 0 ? (
              <EmptyState
                title="0 events"
                detail="No timeline events are recorded for this ticket."
              />
            ) : (
              <Timeline events={timeline.data?.events ?? []} />
            )}
          </section>
          <section className="panel p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="font-bold">Assignment history</h2>
              {assignmentHistory.data && (
                <span className="text-xs text-muted">
                  {assignmentHistory.data.length} event(s)
                </span>
              )}
            </div>
            {assignmentHistory.isLoading ? (
              <LoadingSkeleton rows={3} />
            ) : assignmentHistory.isError ? (
              <ErrorState
                title="Assignment history unavailable"
                detail="The assignment history endpoint did not return data."
                retry={() => assignmentHistory.refetch()}
              />
            ) : assignmentHistory.data &&
              assignmentHistory.data.length > 0 ? (
              <div className="space-y-3">
                {assignmentHistory.data.map((event) => (
                  <div
                    key={event.id}
                    className="rounded-xl bg-[var(--surface-2)] p-3 text-sm"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <span className="font-semibold">
                        {humanize(event.event_type)}
                      </span>
                      <span className="text-xs text-muted">
                        {formatDate(event.created_at)}
                      </span>
                    </div>
                    <p className="mt-1 text-muted">
                      {event.reason ?? "No reason recorded."}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState
                title="No assignment events"
                detail="This ticket has not been assigned yet."
              />
            )}
          </section>
        </div>
        <aside className="space-y-5">
          <section className="panel p-5">
            <h2 className="font-bold">Operational context</h2>
            {context.isLoading ? (
              <div className="mt-4">
                <LoadingSkeleton rows={3} />
              </div>
            ) : context.isError ? (
              <div className="mt-4">
                <ErrorState
                  title="Context unavailable"
                  retry={() => context.refetch()}
                />
              </div>
            ) : (
              <div className="mt-4 space-y-3">
                <div>
                  <p className="text-xs font-bold uppercase text-muted">
                    Current status
                  </p>
                  <StatusBadge
                    value={context.data?.lifecycle_state ?? data.status}
                  />
                </div>
                <div>
                  <p className="text-xs font-bold uppercase text-muted">
                    Assigned agent
                  </p>
                  <p className="mt-1 text-sm font-semibold">
                    {assignment.data?.agent_full_name ?? "Unassigned"}
                  </p>
                </div>
                <JsonViewer
                  value={context.data?.approval_state}
                  label="Approval"
                />
              </div>
            )}
          </section>
          <section className="panel p-5">
            <h2 className="font-bold">Assignment</h2>
            {assignment.isLoading ? (
              <div className="mt-4">
                <LoadingSkeleton rows={3} />
              </div>
            ) : assignment.isError ? (
              <div className="mt-4">
                <ErrorState
                  title="Assignment unavailable"
                  detail="The assignment endpoint did not return data."
                  retry={() => assignment.refetch()}
                />
              </div>
            ) : (
              <div className="mt-3 space-y-3 text-sm">
                <p>
                  <span className="font-semibold">Queue:</span>{" "}
                  {assignment.data?.queue_name ?? "Unqueued"}
                </p>
                <p>
                  <span className="font-semibold">Assignee:</span>{" "}
                  {assignment.data?.agent_full_name ?? "Unassigned"}
                </p>
                {assignment.data?.assignment_source && (
                  <p>
                    <span className="font-semibold">Source:</span>{" "}
                    {humanize(assignment.data.assignment_source)}
                  </p>
                )}
                {supervisor && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    <button
                      className="button-primary"
                      onClick={() =>
                        {
                          setSelectedQueueId(
                            assignment.data?.queue_id ??
                              queues[0]?.id ??
                              "",
                          );
                          setSelectedAgentProfileId("");
                          setAssignmentReason("");
                          setAssignmentMode(
                            assignment.data ? "reassign" : "assign",
                          );
                        }
                      }
                    >
                      {assignment.data ? "Reassign" : "Assign"}
                    </button>
                    {assignment.data && (
                      <button
                        className="button-secondary"
                        onClick={() => setAssignmentMode("unassign")}
                      >
                        Unassign
                      </button>
                    )}
                  </div>
                )}
                {assignmentMode && (
                  <div
                    role="alertdialog"
                    aria-modal="true"
                    className="rounded-xl border border-amber-300 bg-amber-50 p-4 dark:bg-amber-950"
                  >
                    <h3 className="font-bold">
                      {assignmentMode === "unassign"
                        ? "Confirm unassignment"
                        : assignment.data
                          ? "Reassign ticket"
                          : "Assign ticket"}
                    </h3>
                    {assignmentMode !== "unassign" && (
                      <>
                        <label className="mt-4 block text-xs font-bold uppercase">
                          Queue
                          <select
                            className="field mt-2 h-10 w-full"
                            value={selectedQueueId}
                            onChange={(event) => {
                              setSelectedQueueId(event.target.value);
                              setSelectedAgentProfileId("");
                            }}
                          >
                            <option value="">Select a queue</option>
                            {queues.map((queue) => (
                              <option key={queue.id} value={queue.id}>
                                {queue.display_name}
                              </option>
                            ))}
                          </select>
                        </label>
                        {preview.isError && (
                          <div
                            role="alert"
                            className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200"
                          >
                            {assignmentErrorMessage(preview.error)}
                          </div>
                        )}
                        {preview.data?.error && (
                          <div
                            role="alert"
                            className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-950 dark:text-amber-200"
                          >
                            {preview.data.error}
                          </div>
                        )}
                        {preview.data && !preview.data.error && (
                          <div className="mt-3 rounded-xl bg-surface-secondary p-3 text-sm">
                            <p className="font-semibold">
                              Recommendation:{" "}
                              {preview.data.selected_agent?.agent_full_name ??
                                "No eligible agent"}
                            </p>
                            <p className="mt-1 text-muted">
                              {preview.data.selection_reason}
                            </p>
                            {(preview.data.warnings?.length ?? 0) > 0 && (
                              <p className="mt-2 text-[var(--warning)]">
                                {preview.data.warnings?.join(" ")}
                              </p>
                            )}
                          </div>
                        )}
                        {!preview.isError && (
                          <>
                            <label className="mt-4 block text-xs font-bold uppercase">
                              Agent
                              <select
                                className="field mt-2 h-10 w-full"
                                value={selectedAgentProfileId}
                                onChange={(event) =>
                                  setSelectedAgentProfileId(event.target.value)
                                }
                              >
                                <option value="">Select an agent</option>
                                {(preview.data?.eligible_agents ?? []).map(
                                  (agent) => (
                                    <option
                                      key={agent.agent_profile_id}
                                      value={agent.agent_profile_id}
                                    >
                                      {agent.agent_full_name}
                                    </option>
                                  ),
                                )}
                              </select>
                            </label>
                            {selectedPreviewAgent && (
                              <div className="mt-3 rounded-xl bg-surface-secondary p-3 text-sm">
                                <p>
                                  <span className="font-semibold">Workload:</span>{" "}
                                  {selectedPreviewAgent.active_workload}
                                </p>
                                <p>
                                  <span className="font-semibold">Remaining capacity:</span>{" "}
                                  {selectedPreviewAgent.remaining_capacity}
                                </p>
                                <p>
                                  <span className="font-semibold">Skill:</span>{" "}
                                  {humanize(selectedPreviewAgent.skill_level)}
                                </p>
                              </div>
                            )}
                            {queueWorkload.data && (
                              <p className="mt-3 text-sm text-muted">
                                Queue load:{" "}
                                {String(
                                  (queueWorkload.data as { active_assignment_count?: number }).active_assignment_count ??
                                    "—",
                                )}{" "}
                                active assignments.
                              </p>
                            )}
                            {agentWorkload.data && (
                              <p className="mt-1 text-sm text-muted">
                                Selected agent capacity remaining:{" "}
                                {agentWorkload.data.remaining_capacity}
                              </p>
                            )}
                          </>
                        )}
                      </>
                    )}
                    <label className="mt-4 block text-xs font-bold uppercase">
                      Reason
                      <textarea
                        className="field mt-2 min-h-24 w-full"
                        value={assignmentReason}
                        onChange={(event) =>
                          setAssignmentReason(event.target.value)
                        }
                        placeholder="Optional assignment note"
                      />
                    </label>
                    {mutationError && (
                      <div
                        role="alert"
                        className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200"
                      >
                        {assignmentErrorMessage(mutationError)}
                      </div>
                    )}
                    <div className="mt-4 flex gap-2">
                      <button
                        className="button-primary"
                          disabled={
                          assignMutation.isPending ||
                          unassignMutation.isPending ||
                          (assignmentMode !== "unassign" &&
                            (!selectedQueueId ||
                              !effectiveSelectedAgentProfileId))
                        }
                        onClick={() =>
                          assignmentMode === "unassign"
                            ? unassignMutation.mutate()
                            : assignMutation.mutate()
                        }
                      >
                        {assignMutation.isPending || unassignMutation.isPending
                          ? "Saving..."
                          : assignmentMode === "unassign"
                            ? "Confirm unassign"
                            : assignment.data
                              ? "Confirm reassignment"
                              : "Confirm assignment"}
                      </button>
                      <button
                        className="button-secondary"
                        disabled={
                          assignMutation.isPending || unassignMutation.isPending
                        }
                        onClick={() => {
                          setAssignmentMode(null);
                          setAssignmentReason("");
                        }}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </section>
          <section className="panel p-5">
            <h2 className="font-bold">Approval</h2>
            {!validApprovalId ? (
              <p className="mt-3 text-sm text-muted">
                No approval request is linked to this ticket.
              </p>
            ) : approval.isLoading ? (
              <div className="mt-4">
                <LoadingSkeleton rows={3} />
              </div>
            ) : approval.isError ? (
              <div className="mt-4">
                <ErrorState
                  title="Approval unavailable"
                  detail={approvalErrorMessage(approval.error)}
                  retry={() => approval.refetch()}
                />
              </div>
            ) : approval.data ? (
              <div className="mt-4 space-y-3 text-sm">
                <div className="flex items-center justify-between gap-3">
                  <span className="font-semibold">Pending approval</span>
                  <ApprovalBadge value={approval.data.status} />
                </div>
                <p className="text-muted">
                  {humanize(
                    String(
                      normalizedApprovalAction ?? "recommendation_review",
                    ),
                  )}
                </p>
                <p className="text-xs text-muted">
                  Requested {formatDate(approval.data.created_at)}
                </p>
                <Link
                  className="button-secondary w-full"
                  href={`/dashboard/approvals/${approval.data.id}`}
                >
                  Open approval detail
                </Link>
                <Link
                  className="button-secondary w-full"
                  href={`/dashboard/agent-runs/${approval.data.agent_run_id}`}
                >
                  Open agent trace
                </Link>
              </div>
            ) : null}
          </section>
          {context.data?.related_tickets &&
            context.data.related_tickets.length > 0 && (
              <section className="panel p-5">
                <h2 className="font-bold">Related cases</h2>
                <div className="mt-3 space-y-2">
                  {context.data.related_tickets.map((item, index) => {
                    const id = String(item.ticket_id ?? "");
                    return (
                      <Link
                        key={id || index}
                        href={`/dashboard/tickets/${id}`}
                        className="block rounded-lg bg-[var(--surface-2)] p-3 text-sm font-semibold hover:text-[var(--accent)]"
                      >
                        {String(item.subject ?? id)}
                      </Link>
                    );
                  })}
                </div>
              </section>
            )}
          {context.data && (
            <section className="panel p-5">
              <h2 className="font-bold">Conversation summary</h2>
              <p className="mt-1 text-xs text-muted">
                Historical support continuity, not current ticket truth.
              </p>
              {summaryIsStale && (
                <div className="mt-3 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm font-semibold text-amber-900 dark:bg-amber-950 dark:text-amber-100">
                  Summary generated before the latest ticket update.
                </div>
              )}
              <div className="mt-3">
                <JsonViewer
                  value={{
                    current_status:
                      context.data.lifecycle_state ?? data.status,
                    summary: context.data.current_summary,
                    memories: context.data.memories,
                    warnings: context.data.warnings,
                    freshness: context.data.freshness,
                  }}
                  label="Sanitized support context"
                />
              </div>
            </section>
          )}
        </aside>
      </div>
    </>
  );
}
