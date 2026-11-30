export type ApprovalActionType =
  | "refund_recommendation"
  | "return_replacement_recommendation"
  | "payment_issue_recommendation"
  | "cancellation_recommendation"
  | "escalation_handoff"
  | "draft_review";

const approvalActionTypeAliases: Record<string, ApprovalActionType> = {
  payment_issue_review: "payment_issue_recommendation",
  escalation_recommendation: "escalation_handoff",
};

export const approvalReviewPathByActionType: Record<
  ApprovalActionType,
  string | null
> = {
  refund_recommendation: "refund-review",
  cancellation_recommendation: "cancellation-review",
  return_replacement_recommendation: "return-replacement-review",
  payment_issue_recommendation: "payment-issue-review",
  escalation_handoff: "escalation-review",
  draft_review: null,
};

export function normalizeApprovalActionType(
  value: unknown,
): ApprovalActionType | string | null {
  if (typeof value !== "string" || value.length === 0) return null;
  return approvalActionTypeAliases[value] ?? value;
}

export function approvalReviewPathFromActionType(
  value: unknown,
): string | null {
  const normalized = normalizeApprovalActionType(value);
  if (normalized == null) return null;
  return approvalReviewPathByActionType[
    normalized as ApprovalActionType
  ] ?? null;
}
