"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import type { ReactNode } from "react";
import { MetricCard, MetricGrid } from "@/components/ui/metric-card";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge, RiskBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { formatDate, formatDuration, humanize, timeAgo } from "@/lib/utils";
import type { ActionExecutionDetail, AgentRun } from "@/types/domain";

const executionIdSchema = z.string().uuid();

function statusLabel(status?: string | null) {
  if (status === "waiting_approval" || status === "waiting_for_approval") return "Waiting for approval";
  if (status === "waiting_human") return "Waiting for human";
  if (status === "blocked") return "Policy blocked";
  return humanize(status);
}

function durationBetween(started?: string | null, completed?: string | null) {
  if (!started || !completed) return "In progress";
  const start = new Date(started).getTime();
  const end = new Date(completed).getTime();
  if (Number.isNaN(start) || Number.isNaN(end)) return "Not recorded";
  return formatDuration(Math.max(end - start, 0));
}

function DetailCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="panel p-5">
      <h2 className="text-sm font-extrabold uppercase tracking-wide text-muted">{title}</h2>
      <div className="mt-3">{children}</div>
    </section>
  );
}

function executionDecision(execution: ActionExecutionDetail) {
  if (execution.status === "waiting_approval") return "The AI paused because this action needs human approval before continuing.";
  if (execution.status === "waiting_human") return "The AI handed this work to a human operator for follow-up.";
  if (execution.status === "blocked") return "The AI stopped because product policy blocked the action. This is a protected state, not a crash.";
  if (execution.status === "failed") return execution.last_error_message_safe ?? "The action failed with a safe backend error summary.";
  if (execution.status === "completed") return "The AI action completed successfully.";
  if (execution.status === "running") return "The AI action is currently running.";
  return "The AI action has been recorded and is awaiting its next backend state.";
}

function LegacyRunSummary({ run }: { run: AgentRun }) {
  return (
    <>
      <PageHeader
        eyebrow="AI Operations"
        title={humanize(run.intent ?? "AI workflow")}
        description="This record comes from the legacy agent-run contract because no matching action execution was found."
        actions={<StatusBadge value={statusLabel(run.status)} />}
      />

      <MetricGrid>
        <MetricCard label="Workflow decision" value={run.requires_approval ? "Manual review" : "AI handled"} detail={run.requires_approval ? "Approval gate is present" : "No approval gate recorded"} />
        <MetricCard label="Intent" value={humanize(run.intent)} detail="Classified customer need" />
        <MetricCard label="Risk" value={<RiskBadge value={run.risk_level} />} detail={run.risk_level ? `${humanize(run.risk_level)} risk` : "Risk not scored"} />
        <MetricCard label="Duration" value={durationBetween(run.started_at, run.completed_at)} detail="Workflow elapsed time" />
      </MetricGrid>

      <div className="mt-6 grid gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <DetailCard title="Safe Outcome">
          <p className="text-sm leading-6 text-muted">
            {run.requires_approval
              ? "SupGent AI prepared an outcome that requires human approval before customer-impacting continuation."
              : "SupGent AI completed the workflow without a recorded approval requirement."}
          </p>
        </DetailCard>
        <aside className="space-y-5">
          <DetailCard title="Linked Work">
            <Link className="button-primary w-full" href={`/dashboard/tickets/${run.ticket_id}`}>Open customer ticket</Link>
            {run.approval_requests?.[0] && (
              <Link className="button-secondary mt-3 w-full" href={`/dashboard/approvals/${run.approval_requests[0].id}`}>Open approval</Link>
            )}
          </DetailCard>
        </aside>
      </div>
    </>
  );
}

export default function AgentRunDetailPage() {
  const { agentRunId } = useParams<{ agentRunId: string }>();
  const parsedExecutionId = executionIdSchema.safeParse(agentRunId);
  const validExecutionId = parsedExecutionId.success ? parsedExecutionId.data : null;

  const execution = useQuery({
    queryKey: ["ai-execution", validExecutionId],
    queryFn: () => apiRequest<ActionExecutionDetail>(`/ai/executions/${validExecutionId}`),
    staleTime: 15_000,
    retry: 1,
    enabled: Boolean(validExecutionId),
  });
  const shouldFallbackToLegacy = execution.isError && isApiError(execution.error) && execution.error.status === 404;
  const legacyRun = useQuery({
    queryKey: ["agent-run", validExecutionId],
    queryFn: () => apiRequest<AgentRun>(`/ai/runs/${validExecutionId}`),
    staleTime: 15_000,
    retry: 1,
    enabled: Boolean(validExecutionId) && shouldFallbackToLegacy,
  });

  if (!validExecutionId) return <ErrorState title="Invalid operation identifier" detail="Enter a valid execution or agent-run UUID." />;
  if (execution.isLoading) return <LoadingSkeleton rows={7} />;
  if (shouldFallbackToLegacy) {
    if (legacyRun.isLoading) return <LoadingSkeleton rows={7} />;
    if (legacyRun.isError) return <ErrorState title="AI operation unavailable" detail="No execution or legacy agent run could be loaded for this UUID." retry={() => legacyRun.refetch()} />;
    if (legacyRun.data) return <LegacyRunSummary run={legacyRun.data} />;
  }
  if (execution.isError) {
    return <ErrorState title="AI operation unavailable" detail="The AI execution could not be loaded." retry={() => execution.refetch()} />;
  }
  if (!execution.data) return <ErrorState title="AI operation unavailable" detail="The AI execution could not be loaded." retry={() => execution.refetch()} />;

  const data = execution.data;
  const elapsed = durationBetween(data.started_at, data.completed_at);

  return (
    <>
      <PageHeader
        eyebrow="AI Operations"
        title={humanize(data.action_type)}
        description={`${statusLabel(data.status)} · Started ${data.started_at ? timeAgo(data.started_at) : "not yet"} · Safe execution detail`}
        actions={<StatusBadge value={statusLabel(data.status)} />}
      />

      <MetricGrid>
        <MetricCard label="Execution state" value={statusLabel(data.status)} detail={executionDecision(data)} tone={data.status === "failed" || data.status === "blocked" ? "warn" : undefined} />
        <MetricCard label="Ownership" value={data.handoff_required ? "Human handoff" : data.requires_approval ? "Approval gated" : "AI-owned"} detail={data.handoff_reason ? humanize(data.handoff_reason) : "No handoff reason recorded"} />
        <MetricCard label="Attempts" value={data.attempt_count} detail={data.last_error_code ? humanize(data.last_error_code) : "No safe error recorded"} />
        <MetricCard label="Duration" value={elapsed} detail={`Updated ${formatDate(data.updated_at)}`} />
      </MetricGrid>

      <div className="mt-6 grid gap-5 xl:grid-cols-[minmax(0,1fr)_24rem]">
        <div className="space-y-5">
          <DetailCard title="What Happened">
            <p className="text-sm leading-7">{data.safe_summary ?? executionDecision(data)}</p>
          </DetailCard>

          <DetailCard title="Operational Timeline">
            <ol className="space-y-3 text-sm">
              <li className="rounded-2xl bg-[var(--surface-2)] p-4">
                <p className="font-bold">Execution created</p>
                <p className="mt-1 text-muted">{formatDate(data.created_at)}</p>
              </li>
              {data.started_at && (
                <li className="rounded-2xl bg-[var(--surface-2)] p-4">
                  <p className="font-bold">Action started</p>
                  <p className="mt-1 text-muted">{formatDate(data.started_at)}</p>
                </li>
              )}
              {data.completed_at && (
                <li className="rounded-2xl bg-[var(--surface-2)] p-4">
                  <p className="font-bold">Action completed</p>
                  <p className="mt-1 text-muted">{formatDate(data.completed_at)}</p>
                </li>
              )}
              {data.status === "waiting_approval" && (
                <li className="rounded-2xl border border-amber-400 bg-amber-50 p-4 text-amber-950 dark:bg-amber-950 dark:text-amber-100">
                  <p className="font-bold">Waiting for human approval</p>
                  <p className="mt-1">Decision is available from the linked approval when the backend provides an approval request ID.</p>
                </li>
              )}
              {data.status === "blocked" && (
                <li className="rounded-2xl border border-amber-400 bg-amber-50 p-4 text-amber-950 dark:bg-amber-950 dark:text-amber-100">
                  <p className="font-bold">Policy blocked</p>
                  <p className="mt-1">The workflow stopped because policy controls prevented the action.</p>
                </li>
              )}
            </ol>
          </DetailCard>

          {data.last_error_message_safe && (
            <DetailCard title="Safe Error Summary">
              <p className="text-sm leading-6 text-muted">{data.last_error_message_safe}</p>
            </DetailCard>
          )}
        </div>

        <aside className="space-y-5">
          <DetailCard title="Context">
            <dl className="space-y-3 text-sm">
              <div>
                <dt className="text-xs font-bold uppercase text-muted">Tool</dt>
                <dd className="mt-1 font-semibold">{humanize(data.tool_name)}</dd>
              </div>
              <div>
                <dt className="text-xs font-bold uppercase text-muted">Approval</dt>
                <dd className="mt-1 font-semibold">{data.approval_status ? humanize(data.approval_status) : data.approval_request_id ? "Requested" : "Not required"}</dd>
              </div>
              <div>
                <dt className="text-xs font-bold uppercase text-muted">Conversation</dt>
                <dd className="mt-1 font-semibold">{data.conversation_id ? "Linked conversation available" : "Not recorded"}</dd>
              </div>
            </dl>
          </DetailCard>

          <DetailCard title="Actions">
            {data.ticket_id ? <Link className="button-primary w-full" href={`/dashboard/tickets/${data.ticket_id}`}>Open customer ticket</Link> : <p className="text-sm text-muted">No linked ticket was recorded.</p>}
            {data.approval_request_id && (
              <Link className="button-secondary mt-3 w-full" href={`/dashboard/approvals/${data.approval_request_id}`}>
                Open approval
              </Link>
            )}
            <p className="mt-4 text-xs leading-5 text-muted">
              Resume controls are hidden until the backend exposes an explicit resume-capable state for this execution.
            </p>
          </DetailCard>
        </aside>
      </div>
    </>
  );
}
