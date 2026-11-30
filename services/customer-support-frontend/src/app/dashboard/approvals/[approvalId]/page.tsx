"use client";

import { useMemo, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { z } from "zod";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { ApprovalBadge, StatusBadge } from "@/components/ui/status-badge";
import { useToast } from "@/components/ui/toast";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import {
  approvalReviewPathFromActionType,
  normalizeApprovalActionType,
} from "@/lib/approval-actions";
import { formatDate, humanize } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type { Approval, ApprovalDecisionResponse } from "@/types/domain";

const approvalIdSchema = z.string().uuid();

function approvalErrorMessage(error: Error) {
  if (!isApiError(error)) return "Approval request could not be loaded.";
  if (error.status === 400 || error.status === 422) return "Invalid approval identifier.";
  if (error.status === 403) return "You do not have permission to view this approval.";
  if (error.status === 404) return "Approval request not found.";
  return "Approval request could not be loaded.";
}

function mutationErrorMessage(error: Error) {
  if (!isApiError(error)) return "The approval decision could not be saved.";
  if (error.status === 403) return "Your account is not allowed to review approvals.";
  if (error.status === 404) return "This approval no longer exists.";
  if (error.status === 409) return "This approval was already decided by another reviewer.";
  if (error.status === 422) return error.message;
  return "The approval decision could not be saved.";
}

function metadataString(metadata: Record<string, unknown>, key: string) {
  const value = metadata[key];
  return typeof value === "string" && value.trim().length > 0 ? value : null;
}

function metadataStringArray(metadata: Record<string, unknown>, key: string) {
  const value = metadata[key];
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function safeReviewFacts(reviewData?: Record<string, unknown>) {
  if (!reviewData) return [];
  const safeKeys = [
    "recommendation_summary",
    "eligibility_summary",
    "policy_summary",
    "customer_summary",
    "order_summary",
    "risk_summary",
    "approval_status",
    "action_type",
  ];
  return safeKeys.flatMap((key) => {
    const value = reviewData[key];
    return typeof value === "string" && value.trim().length > 0
      ? [{ label: humanize(key), value }]
      : [];
  });
}

function DetailCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="panel p-5">
      <h2 className="text-sm font-extrabold uppercase tracking-wide text-muted">{title}</h2>
      <div className="mt-3">{children}</div>
    </section>
  );
}

export default function ApprovalDetailPage() {
  const { user, loading, status, role } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const { approvalId } = useParams<{ approvalId: string }>();
  const parsedApprovalId = approvalIdSchema.safeParse(approvalId);
  const validApprovalId = parsedApprovalId.success ? parsedApprovalId.data : null;
  const [confirming, setConfirming] = useState<"approve" | "reject" | null>(null);
  const [reviewerNotes, setReviewerNotes] = useState("");

  const canViewApproval = (role ?? user?.role) === "supervisor" || (role ?? user?.role) === "administrator";

  const approval = useQuery({
    queryKey: ["approval", validApprovalId],
    queryFn: () => apiRequest<Approval>(`/ai/approvals/${validApprovalId}`),
    enabled: Boolean(validApprovalId) && canViewApproval,
  });

  const normalizedActionType = normalizeApprovalActionType(approval.data?.approval_metadata?.action_type);
  const reviewSuffix = approvalReviewPathFromActionType(approval.data?.approval_metadata?.action_type);
  const review = useQuery({
    queryKey: ["approval-review", validApprovalId, reviewSuffix],
    queryFn: () => apiRequest<Record<string, unknown>>(`/ai/approvals/${validApprovalId}/${reviewSuffix}`),
    enabled: Boolean(validApprovalId && reviewSuffix) && canViewApproval,
  });

  const canReview = useMemo(() => canViewApproval, [canViewApproval]);
  const finalDecision = approval.data?.status === "approved" || approval.data?.status === "rejected" || approval.data?.status === "cancelled";

  async function invalidateOperationalQueries(data?: ApprovalDecisionResponse) {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["approval", validApprovalId] }),
      queryClient.invalidateQueries({ queryKey: ["approval-review", validApprovalId] }),
      queryClient.invalidateQueries({ queryKey: ["approvals"] }),
      queryClient.invalidateQueries({ queryKey: ["ai-executions"] }),
      queryClient.invalidateQueries({ queryKey: ["ai-execution"] }),
      queryClient.invalidateQueries({ queryKey: ["ai-activity"] }),
      queryClient.invalidateQueries({ queryKey: ["ticket", data?.approval?.agent_run_id] }),
      queryClient.invalidateQueries({ queryKey: ["tickets"] }),
      queryClient.invalidateQueries({ queryKey: ["ticket-context"] }),
      queryClient.invalidateQueries({ queryKey: ["ticket-timeline"] }),
      queryClient.invalidateQueries({ queryKey: ["agent-run"] }),
      queryClient.invalidateQueries({ queryKey: ["agent-runs"] }),
      queryClient.invalidateQueries({ queryKey: ["agent-trace"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard", "inbox"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard", "supervisor"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard", "command-center"] }),
      queryClient.invalidateQueries({ queryKey: ["notifications"] }),
      queryClient.invalidateQueries({ queryKey: ["analytics"] }),
    ]);
  }

  const approveMutation = useMutation({
    mutationFn: () =>
      apiRequest<ApprovalDecisionResponse>(`/ai/approvals/${validApprovalId}/approve`, {
        method: "POST",
        body: { reviewer_notes: reviewerNotes.trim() || null },
      }),
    onSuccess: async (response) => {
      setConfirming(null);
      setReviewerNotes("");
      await invalidateOperationalQueries(response);
      toast({
        title: "Recommendation approved",
        detail: "The approval, linked AI workflow, inbox, and dashboards were refreshed.",
      });
    },
  });

  const rejectMutation = useMutation({
    mutationFn: () =>
      apiRequest<ApprovalDecisionResponse>(`/ai/approvals/${validApprovalId}/reject`, {
        method: "POST",
        body: { reviewer_notes: reviewerNotes.trim() || null },
      }),
    onSuccess: async (response) => {
      setConfirming(null);
      setReviewerNotes("");
      await invalidateOperationalQueries(response);
      toast({
        title: "Recommendation rejected",
        detail: "The approval, linked AI workflow, inbox, and dashboards were refreshed.",
      });
    },
  });

  const decisionPending = approveMutation.isPending || rejectMutation.isPending;
  const mutationError = approveMutation.error || rejectMutation.error;

  if (!validApprovalId) return <ErrorState title="Invalid approval identifier." detail="Enter a valid approval UUID." />;
  if (loading || status === "loading") return <LoadingSkeleton rows={6} />;
  if (!canViewApproval) return <ErrorState title="Approval unavailable" detail="You do not have permission to view this approval." />;
  if (approval.isLoading) return <LoadingSkeleton rows={6} />;
  if (approval.isError) {
    return <ErrorState title="Approval unavailable" detail={approvalErrorMessage(approval.error)} retry={() => approval.refetch()} />;
  }
  if (!approval.data) {
    return <ErrorState title="Approval unavailable" detail="Approval request could not be loaded." retry={() => approval.refetch()} />;
  }

  const data = approval.data;
  const metadata = data.approval_metadata ?? {};
  const actionTitle = typeof normalizedActionType === "string" ? humanize(normalizedActionType) : "Recommendation Review";
  const riskLevel = metadataString(metadata, "risk_level");
  const reasonCodes = metadataStringArray(metadata, "risk_reasons");
  const policySources = metadataStringArray(metadata, "policy_sources");
  const facts = safeReviewFacts(review.data);

  return (
    <>
      <PageHeader
        eyebrow="Approval review"
        title={actionTitle}
        description={`Requested ${formatDate(data.created_at)} by SupGent AI. Review the outcome, context, and risk before deciding.`}
        actions={<ApprovalBadge value={data.status} />}
      />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_24rem]">
        <div className="space-y-5">
          <DetailCard title="What SupGent AI Wants To Do">
            <p className="whitespace-pre-wrap text-sm leading-7">{data.draft_content || "No customer-facing draft was provided for this approval."}</p>
          </DetailCard>

          <DetailCard title="Why This Needs Human Review">
            <p className="text-sm leading-6 text-muted">{data.reason || "The backend did not provide a review reason."}</p>
            {reasonCodes.length > 0 && (
              <div className="mt-4 flex flex-wrap gap-2">
                {reasonCodes.map((reason) => (
                  <span key={reason} className="rounded-full bg-[var(--surface-2)] px-3 py-1 text-xs font-bold">
                    {humanize(reason)}
                  </span>
                ))}
              </div>
            )}
          </DetailCard>

          <DetailCard title="Context The Reviewer Can Trust">
            {review.isLoading ? (
              <LoadingSkeleton rows={3} />
            ) : facts.length > 0 ? (
              <dl className="grid gap-3 md:grid-cols-2">
                {facts.map((fact) => (
                  <div key={fact.label} className="rounded-2xl bg-[var(--surface-2)] p-4">
                    <dt className="text-xs font-bold uppercase text-muted">{fact.label}</dt>
                    <dd className="mt-1 text-sm leading-6">{fact.value}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="text-sm text-muted">
                No specialized safe summary fields were returned. Continue with the recommendation, reason, and linked AI run.
              </p>
            )}
          </DetailCard>

          <DetailCard title="Risk And Policy">
            <div className="flex flex-wrap items-center gap-2">
              {riskLevel ? <StatusBadge value={riskLevel} /> : <span className="rounded-full bg-[var(--surface-2)] px-3 py-1 text-xs font-bold text-muted">Risk not scored</span>}
              {riskLevel === "high" || riskLevel === "critical" ? (
                <span className="rounded-full border border-amber-400 px-3 py-1 text-xs font-extrabold uppercase text-amber-700">Not color-only: high review attention</span>
              ) : null}
            </div>
            <p className="mt-4 text-sm text-muted">
              {policySources.length > 0
                ? `${policySources.length} policy source(s) are referenced by the backend review packet.`
                : "No policy source count was recorded for this approval."}
            </p>
          </DetailCard>
        </div>

        <aside className="space-y-5">
          <DetailCard title="AI State">
            <dl className="space-y-3 text-sm">
              <div>
                <dt className="text-xs font-bold uppercase text-muted">Review status</dt>
                <dd className="mt-1"><ApprovalBadge value={data.status} /></dd>
              </div>
              <div>
                <dt className="text-xs font-bold uppercase text-muted">Action</dt>
                <dd className="mt-1 font-semibold">{actionTitle}</dd>
              </div>
              <div>
                <dt className="text-xs font-bold uppercase text-muted">Reviewed at</dt>
                <dd className="mt-1 font-semibold">{formatDate(data.reviewed_at)}</dd>
              </div>
              <div>
                <dt className="text-xs font-bold uppercase text-muted">Expires</dt>
                <dd className="mt-1 font-semibold">{formatDate(data.expires_at)}</dd>
              </div>
            </dl>
          </DetailCard>

          {canReview && !finalDecision && (
            <DetailCard title="Decision">
              <p className="text-sm text-muted">Final decisions are handled by the backend and cannot be submitted twice.</p>
              <div className="mt-4 flex gap-2">
                <button className="button-primary" disabled={decisionPending} onClick={() => setConfirming("approve")}>
                  Approve recommendation
                </button>
                <button className="button-secondary" disabled={decisionPending} onClick={() => setConfirming("reject")}>
                  Reject recommendation
                </button>
              </div>
              {confirming && (
                <div role="alertdialog" aria-modal="true" className="mt-4 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950 dark:bg-amber-950 dark:text-amber-100">
                  <h3 className="font-bold">Confirm {confirming === "approve" ? "approval" : "rejection"}</h3>
                  <p className="mt-2">
                    {confirming === "approve"
                      ? "This finalizes the human review and allows the approved workflow outcome to continue."
                      : "This finalizes the human review and prevents this recommendation from executing."}
                  </p>
                  <label className="mt-4 block text-xs font-bold uppercase">
                    Reviewer notes
                    <textarea
                      className="field mt-2 min-h-28 w-full"
                      value={reviewerNotes}
                      onChange={(event) => setReviewerNotes(event.target.value)}
                      placeholder={confirming === "reject" ? "Required reason for rejection" : "Optional approval note"}
                    />
                  </label>
                  {mutationError && (
                    <div role="alert" className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200">
                      {mutationErrorMessage(mutationError)}
                    </div>
                  )}
                  <div className="mt-4 flex gap-2">
                    <button
                      className="button-primary"
                      disabled={decisionPending || (confirming === "reject" && reviewerNotes.trim().length === 0)}
                      onClick={() => (confirming === "approve" ? approveMutation.mutate() : rejectMutation.mutate())}
                    >
                      {decisionPending ? "Saving decision..." : confirming === "approve" ? "Confirm approval" : "Confirm rejection"}
                    </button>
                    <button
                      className="button-secondary"
                      disabled={decisionPending}
                      onClick={() => {
                        setConfirming(null);
                        setReviewerNotes("");
                      }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </DetailCard>
          )}

          {finalDecision && (
            <DetailCard title="Decision">
              <p className="text-sm text-muted">This approval already has a final decision and can no longer be changed from the dashboard.</p>
              {data.reviewer_notes && <p className="mt-3 rounded-xl bg-[var(--surface-2)] p-4 text-sm">{data.reviewer_notes}</p>}
            </DetailCard>
          )}

          <Link className="button-secondary w-full" href={`/dashboard/agent-runs/${data.agent_run_id}`}>
            Open linked AI operation
          </Link>
        </aside>
      </div>
    </>
  );
}
