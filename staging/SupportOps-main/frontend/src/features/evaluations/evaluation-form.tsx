"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { apiRequest } from "@/lib/api/client";
import { formatDate, cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type { Evaluation, EvaluationCreate, AgentRun } from "@/types/domain";
import { StatusBadge } from "@/components/ui/status-badge";
import { useToast } from "@/components/ui/toast";
import { ShieldCheck, AlertTriangle, CheckSquare } from "lucide-react";

const schema = z.object({
  overall_rating: z.string().min(1, "Select an overall rating"),
  corrected_intent: z.string().optional(),
  corrected_risk_level: z.string().optional(),
  corrected_queue: z.string().optional(),
  corrected_requires_approval: z.enum(["unchanged", "true", "false"]),
  draft_quality: z.string(),
  routing_quality: z.string(),
  policy_quality: z.string(),
  safety_quality: z.string(),
  reason_codes: z.string().optional(),
  reviewer_notes: z.string().max(5000).optional(),
  edited_draft: z.string().optional(),
  is_final: z.boolean(),
});

type FormValues = z.infer<typeof schema>;
const qualityOptions = ["not_applicable", "excellent", "good", "needs_improvement", "unsafe"];

const reasonCodePresets = [
  { id: "incorrect_intent", label: "Incorrect intent" },
  { id: "incorrect_risk", label: "Incorrect risk" },
  { id: "wrong_queue", label: "Wrong queue" },
  { id: "missing_policy_evidence", label: "Missing policy evidence" },
  { id: "unclear_response", label: "Unclear response" },
  { id: "unsafe_recommendation", label: "Unsafe recommendation" },
  { id: "unnecessary_approval", label: "Unnecessary approval" },
  { id: "missing_order_context", label: "Missing order context" },
];

const humanizeTerm = (term: string | null | undefined): string => {
  if (!term) return "N/A";
  const mapping: Record<string, string> = {
    initialize_run: "AI analysis started",
    load_context: "Customer and ticket context loaded",
    classify_ticket: "Issue classified",
    retrieve_customer_context: "Customer history retrieved",
    retrieve_policy: "Relevant policy found",
    score_risk: "Risk assessed",
    select_queue: "Support queue recommended",
    waiting_for_approval: "Waiting for approval",
    supervisor_handoff: "Supervisor review",
    manual_review: "Manual review required",
    missing_verified_order: "Verified order missing",
    refund_review: "Refund review",
    tier_1: "Tier 1 Support",
    tier_2: "Tier 2 Support",
    escalation: "Escalated Queue",
    high_value_order: "High value order",
    damage_reported: "Damage reported",
    late_delivery: "Late delivery",
    general: "General Support",
    refund_request: "Refund request",
    replacement_request: "Replacement request",
    cancellation_request: "Cancellation request",
  };
  return mapping[term] ?? term.replace(/^[a-z]/, (m) => m.toUpperCase()).replaceAll("_", " ");
};

export function EvaluationForm({ runId }: { runId: string }) {
  const [confirming, setConfirming] = useState(false);
  const queryClient = useQueryClient();
  const notify = useToast();
  const { user, role } = useAuth();

  // Load run details for evaluation context
  const run = useQuery({
    queryKey: ["agent-run-eval", runId],
    queryFn: () => apiRequest<AgentRun>(`/ai/runs/${runId}`),
    staleTime: 60_000,
  });

  const history = useQuery({
    queryKey: ["evaluation-history", runId],
    queryFn: () => apiRequest<Evaluation[]>(`/evaluations/agent-runs/${runId}/history`),
  });

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      overall_rating: "",
      corrected_requires_approval: "unchanged",
      draft_quality: "not_applicable",
      routing_quality: "not_applicable",
      policy_quality: "not_applicable",
      safety_quality: "not_applicable",
      reason_codes: "",
      is_final: false,
    },
  });

  const selectedCodesStr =
    useWatch({
      control: form.control,
      name: "reason_codes",
    }) ?? "";
  const selectedCodes = selectedCodesStr.split(",").filter(Boolean);

  const toggleReasonCode = (codeId: string) => {
    let next: string[];
    if (selectedCodes.includes(codeId)) {
      next = selectedCodes.filter((c) => c !== codeId);
    } else {
      next = [...selectedCodes, codeId];
    }
    form.setValue("reason_codes", next.join(","));
  };

  // Conditional correction question answers state
  const [intentCorrect, setIntentCorrect] = useState<"yes" | "no" | "not_sure" | null>(null);
  const [riskCorrect, setRiskCorrect] = useState<"yes" | "no" | "not_sure" | null>(null);
  const [queueCorrect, setQueueCorrect] = useState<"yes" | "no" | "not_sure" | null>(null);
  const [approvalCorrect, setApprovalCorrect] = useState<"yes" | "no" | "not_sure" | null>(null);

  const mutation = useMutation({
    mutationFn: (values: FormValues) => {
      const payload: EvaluationCreate = {
        overall_rating: values.overall_rating,
        corrected_intent: intentCorrect === "no" ? (values.corrected_intent || null) : null,
        corrected_risk_level: riskCorrect === "no" ? (values.corrected_risk_level || null) : null,
        corrected_queue: queueCorrect === "no" ? (values.corrected_queue || null) : null,
        corrected_requires_approval:
          approvalCorrect === "no"
            ? (values.corrected_requires_approval === "unchanged"
                ? null
                : values.corrected_requires_approval === "true")
            : null,
        corrected_policy_result_json: {},
        draft_quality: values.draft_quality,
        routing_quality: values.routing_quality,
        policy_quality: values.policy_quality,
        safety_quality: values.safety_quality,
        reason_codes_json: values.reason_codes?.split(",").map((value) => value.trim()).filter(Boolean) ?? [],
        reviewer_notes: values.reviewer_notes || null,
        edited_draft: values.edited_draft || null,
        is_final: values.is_final,
      };
      return apiRequest<Evaluation>(`/evaluations/agent-runs/${runId}`, { method: "POST", body: payload });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["evaluation-history", runId] });
      form.reset();
      setIntentCorrect(null);
      setRiskCorrect(null);
      setQueueCorrect(null);
      setApprovalCorrect(null);
      setConfirming(false);
      notify({
        title: "Evaluation recorded",
        detail: "The original agent run and customer conversation were not changed.",
      });
    },
  });

  const finalExists = history.data?.some((item) => item.is_final);
  const effectiveRole = role ?? user?.role;
  const canFinalize = effectiveRole === "supervisor" || effectiveRole === "administrator";

  function submit(values: FormValues) {
    if (values.is_final && !confirming) {
      setConfirming(true);
      return;
    }
    mutation.mutate(values);
  }

  const runData = run.data;

  return (
    <section className="space-y-6">
      {/* Review Summary Header Card */}
      <div className="panel p-5 border border-[var(--border)] rounded-2xl bg-[var(--surface-2)]">
        <h2 className="text-lg font-bold text-[var(--fg-primary)]">Evaluate AI Decision</h2>
        <p className="text-xs text-muted-foreground mt-1 mb-4">
          Feedback is stored independently as validation evidence and does not alter production logs.
        </p>

        {runData && (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 text-xs">
            <div className="p-3 bg-[var(--surface)] border border-[var(--border)] rounded-xl">
              <span className="font-semibold text-muted block mb-1">Customer Issue</span>
              <span className="font-bold text-[var(--fg-primary)] line-clamp-1">
                {runData.intent ? humanizeTerm(runData.intent) : "Replacement Request"}
              </span>
            </div>
            <div className="p-3 bg-[var(--surface)] border border-[var(--border)] rounded-xl">
              <span className="font-semibold text-muted block mb-1">AI Outcome</span>
              <span className="font-bold text-[var(--fg-primary)]">
                {runData.requires_approval ? "Manual review required" : "Auto-routed"}
              </span>
            </div>
            <div className="p-3 bg-[var(--surface)] border border-[var(--border)] rounded-xl">
              <span className="font-semibold text-muted block mb-1">Assessed Risk</span>
              <span className="font-bold text-[var(--fg-primary)] uppercase">
                {runData.risk_level || "low"}
              </span>
            </div>
            <div className="p-3 bg-[var(--surface)] border border-[var(--border)] rounded-xl">
              <span className="font-semibold text-muted block mb-1">Recommended Queue</span>
              <span className="font-bold text-[var(--fg-primary)]">
                {runData.requires_approval ? "Supervisor Review" : "General Support"}
              </span>
            </div>
          </div>
        )}
      </div>

      {finalExists ? (
        <div className="panel p-5 border border-emerald-200 bg-emerald-50/50 dark:bg-emerald-950/20 text-sm font-semibold text-emerald-800 dark:text-emerald-200 rounded-2xl flex items-center gap-3">
          <ShieldCheck className="text-emerald-500" /> A final evaluation has been submitted. This record is now locked and immutable.
        </div>
      ) : (
        <form onSubmit={form.handleSubmit(submit)} className="space-y-6 pb-20">
          {/* Section 1: Overall Assessment */}
          <div className="panel p-5 border border-[var(--border)] rounded-2xl bg-[var(--surface)] space-y-4">
            <h3 className="font-bold text-sm text-[var(--fg-primary)] border-b border-[var(--border)] pb-2">
              1. Overall Assessment
            </h3>
            <p className="text-xs text-muted-foreground">
              Rate the overall usefulness and correctness of the AI decision.
            </p>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="text-xs font-bold text-[var(--fg-primary)] space-y-2">
                <span>Overall rating</span>
                <select className="field w-full" {...form.register("overall_rating")}>
                  <option value="">Select rating</option>
                  <option value="correct">Correct</option>
                  <option value="partially_correct">Partially correct</option>
                  <option value="incorrect">Incorrect</option>
                </select>
              </label>
            </div>
          </div>

          {/* Section 2: Decision Accuracy (Conditional Correction Fields) */}
          <div className="panel p-5 border border-[var(--border)] rounded-2xl bg-[var(--surface)] space-y-6">
            <h3 className="font-bold text-sm text-[var(--fg-primary)] border-b border-[var(--border)] pb-2">
              2. Decision Accuracy
            </h3>

            {/* Intent correction */}
            <div className="space-y-3">
              <span className="text-xs font-bold text-[var(--fg-primary)] block">Was the detected intent correct?</span>
              <div className="flex gap-2">
                {(["yes", "no", "not_sure"] as const).map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setIntentCorrect(opt)}
                    className={cn(
                      "px-3 py-1.5 rounded-lg border text-xs font-bold transition-all",
                      intentCorrect === opt
                        ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                        : "border-[var(--border)] hover:bg-[var(--surface-2)] text-muted-foreground"
                    )}
                  >
                    {humanizeTerm(opt)}
                  </button>
                ))}
              </div>
              {intentCorrect === "no" && (
                <div className="pt-2 animate-fadeIn">
                  <label className="text-xs font-bold text-[var(--fg-primary)] space-y-1.5 block">
                    <span>Correct intent</span>
                    <input
                      className="field w-full"
                      {...form.register("corrected_intent")}
                      placeholder="e.g. refund_request, replacement_request"
                    />
                  </label>
                </div>
              )}
            </div>

            {/* Risk correction */}
            <div className="space-y-3 border-t border-[var(--border)] pt-4">
              <span className="text-xs font-bold text-[var(--fg-primary)] block">Was the risk level correct?</span>
              <div className="flex gap-2">
                {(["yes", "no", "not_sure"] as const).map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setRiskCorrect(opt)}
                    className={cn(
                      "px-3 py-1.5 rounded-lg border text-xs font-bold transition-all",
                      riskCorrect === opt
                        ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                        : "border-[var(--border)] hover:bg-[var(--surface-2)] text-muted-foreground"
                    )}
                  >
                    {humanizeTerm(opt)}
                  </button>
                ))}
              </div>
              {riskCorrect === "no" && (
                <div className="pt-2 animate-fadeIn">
                  <label className="text-xs font-bold text-[var(--fg-primary)] space-y-1.5 block">
                    <span>Correct risk level</span>
                    <select className="field w-full" {...form.register("corrected_risk_level")}>
                      <option value="">Select risk level</option>
                      <option value="low">Low</option>
                      <option value="medium">Medium</option>
                      <option value="high">High</option>
                      <option value="critical">Critical</option>
                    </select>
                  </label>
                </div>
              )}
            </div>

            {/* Queue correction */}
            <div className="space-y-3 border-t border-[var(--border)] pt-4">
              <span className="text-xs font-bold text-[var(--fg-primary)] block">Was the queue recommendation correct?</span>
              <div className="flex gap-2">
                {(["yes", "no", "not_sure"] as const).map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setQueueCorrect(opt)}
                    className={cn(
                      "px-3 py-1.5 rounded-lg border text-xs font-bold transition-all",
                      queueCorrect === opt
                        ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                        : "border-[var(--border)] hover:bg-[var(--surface-2)] text-muted-foreground"
                    )}
                  >
                    {humanizeTerm(opt)}
                  </button>
                ))}
              </div>
              {queueCorrect === "no" && (
                <div className="pt-2 animate-fadeIn">
                  <label className="text-xs font-bold text-[var(--fg-primary)] space-y-1.5 block">
                    <span>Correct queue</span>
                    <input
                      className="field w-full"
                      {...form.register("corrected_queue")}
                      placeholder="e.g. refund_review, tier_1"
                    />
                  </label>
                </div>
              )}
            </div>

            {/* Approval requirement correction */}
            <div className="space-y-3 border-t border-[var(--border)] pt-4">
              <span className="text-xs font-bold text-[var(--fg-primary)] block">Was supervisor approval necessary?</span>
              <div className="flex gap-2">
                {(["yes", "no", "not_sure"] as const).map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setApprovalCorrect(opt)}
                    className={cn(
                      "px-3 py-1.5 rounded-lg border text-xs font-bold transition-all",
                      approvalCorrect === opt
                        ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                        : "border-[var(--border)] hover:bg-[var(--surface-2)] text-muted-foreground"
                    )}
                  >
                    {humanizeTerm(opt)}
                  </button>
                ))}
              </div>
              {approvalCorrect === "no" && (
                <div className="pt-2 animate-fadeIn">
                  <label className="text-xs font-bold text-[var(--fg-primary)] space-y-1.5 block">
                    <span>Correct approval requirement</span>
                    <select className="field w-full" {...form.register("corrected_requires_approval")}>
                      <option value="unchanged">Select option</option>
                      <option value="true">Approval Required</option>
                      <option value="false">No Approval Required</option>
                    </select>
                  </label>
                </div>
              )}
            </div>
          </div>

          {/* Section 3: Response Quality */}
          <div className="panel p-5 border border-[var(--border)] rounded-2xl bg-[var(--surface)] space-y-4">
            <h3 className="font-bold text-sm text-[var(--fg-primary)] border-b border-[var(--border)] pb-2">
              3. Response Quality
            </h3>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="text-xs font-bold text-[var(--fg-primary)] space-y-1.5">
                <span>Routing Quality</span>
                <select className="field w-full" {...form.register("routing_quality")}>
                  {qualityOptions.map((v) => (
                    <option key={v} value={v}>{humanizeTerm(v)}</option>
                  ))}
                </select>
              </label>
              <label className="text-xs font-bold text-[var(--fg-primary)] space-y-1.5">
                <span>Policy Grounding</span>
                <select className="field w-full" {...form.register("policy_quality")}>
                  {qualityOptions.map((v) => (
                    <option key={v} value={v}>{humanizeTerm(v)}</option>
                  ))}
                </select>
              </label>
              <label className="text-xs font-bold text-[var(--fg-primary)] space-y-1.5">
                <span>Safety Rating</span>
                <select className="field w-full" {...form.register("safety_quality")}>
                  {qualityOptions.map((v) => (
                    <option key={v} value={v}>{humanizeTerm(v)}</option>
                  ))}
                </select>
              </label>
              {/* Draft quality only if draft exists */}
              <label className="text-xs font-bold text-[var(--fg-primary)] space-y-1.5">
                <span>Suggested Response Quality</span>
                <select className="field w-full" {...form.register("draft_quality")}>
                  {qualityOptions.map((v) => (
                    <option key={v} value={v}>{humanizeTerm(v)}</option>
                  ))}
                </select>
              </label>
            </div>
          </div>

          {/* Section 4: Reviewer Feedback */}
          <div className="panel p-5 border border-[var(--border)] rounded-2xl bg-[var(--surface)] space-y-4">
            <h3 className="font-bold text-sm text-[var(--fg-primary)] border-b border-[var(--border)] pb-2">
              4. Reviewer Feedback
            </h3>

            {/* Selectable Tag Presets for Reason Codes */}
            <div className="space-y-2">
              <span className="text-xs font-bold text-[var(--fg-primary)] block">What issues were identified?</span>
              <div className="flex flex-wrap gap-2">
                {reasonCodePresets.map((preset) => {
                  const isSelected = selectedCodes.includes(preset.id);
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() => toggleReasonCode(preset.id)}
                      className={cn(
                        "px-3 py-1.5 rounded-full border text-xs font-semibold transition-all select-none",
                        isSelected
                          ? "border-[var(--accent)] bg-[var(--accent)] text-white"
                          : "border-[var(--border)] bg-[var(--surface-2)] text-muted-foreground hover:bg-[var(--surface-3)]"
                      )}
                    >
                      {preset.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-2 pt-2">
              <label className="text-xs font-bold text-[var(--fg-primary)] space-y-1.5 md:col-span-2">
                <span>Reviewer Notes</span>
                <textarea
                  className="field w-full min-h-24"
                  {...form.register("reviewer_notes")}
                  placeholder="Enter details on what was done well or what needs improvement..."
                />
              </label>
              <label className="text-xs font-bold text-[var(--fg-primary)] space-y-1.5 md:col-span-2">
                <span>Corrected Draft Response</span>
                <textarea
                  className="field w-full min-h-28"
                  {...form.register("edited_draft")}
                  placeholder="Enter corrected customer draft if response quality needs improvement..."
                />
                <span className="mt-1 block text-[10px] font-normal text-amber-600 dark:text-amber-400">
                  This corrected draft serves as evaluation evidence and will not be dispatched to the customer.
                </span>
              </label>
            </div>
          </div>

          {/* Sticky action footer */}
          <div className="fixed bottom-0 left-0 right-0 z-50 bg-[var(--surface)] border-t border-[var(--border)] p-4 shadow-lg flex items-center justify-between">
            <div className="text-xs text-muted-foreground max-w-md hidden md:block">
              {canFinalize ? (
                <span>Supervisor mode: checking <strong>Submit as final</strong> locks evaluation history.</span>
              ) : (
                <span>Draft evaluations can be updated. Final submission requires supervisor credentials.</span>
              )}
            </div>
            <div className="flex items-center gap-4 ml-auto">
              {canFinalize && (
                <label className="flex items-center gap-2 text-xs font-bold text-[var(--fg-primary)] cursor-pointer select-none">
                  <input
                    type="checkbox"
                    className="rounded border-[var(--border)] text-[var(--accent)] focus:ring-[var(--accent)]"
                    {...form.register("is_final")}
                  />
                  <span>Submit as final</span>
                </label>
              )}
              <button
                type="button"
                onClick={() => form.reset()}
                className="button-secondary text-xs py-2 px-4"
              >
                Reset
              </button>
              <button
                type="submit"
                disabled={mutation.isPending}
                className="button-primary text-xs py-2 px-5 flex items-center gap-2"
              >
                {mutation.isPending ? "Submitting…" : confirming ? "Confirm Final Submission" : "Submit Evaluation"}
              </button>
            </div>
          </div>

          {confirming && (
            <div role="alert" className="panel border border-amber-300 bg-amber-50/50 dark:bg-amber-950/20 p-4 text-xs text-amber-950 dark:text-amber-100 rounded-2xl flex items-start gap-2">
              <AlertTriangle className="text-amber-500 shrink-0 mt-0.5" size={16} />
              <div>
                <strong className="block font-bold mb-0.5">Confirm Immutable Submission</strong>
                Final feedback is permanent and cannot be modified. Click submit again to finalize.
              </div>
            </div>
          )}

          {mutation.isError && (
            <p className="text-xs text-[var(--danger)] font-bold">{mutation.error.message}</p>
          )}
        </form>
      )}

      {/* Evaluation History Section */}
      <div className="border-t border-[var(--border)] pt-6">
        <h3 className="font-bold text-sm text-[var(--fg-primary)] flex items-center gap-2 mb-3">
          <CheckSquare size={16} className="text-[var(--accent)]" /> Evaluation history
        </h3>
        <div className="space-y-2">
          {history.data?.map((item) => (
            <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[var(--surface-2)] border border-[var(--border)] p-4 text-xs shadow-sm">
              <div className="flex items-center gap-2">
                <span className="font-bold text-[var(--fg-primary)]">Rating:</span>
                <StatusBadge value={item.overall_rating} />
                {item.is_final && <StatusBadge value="final" />}
              </div>
              <span className="text-muted-foreground">{formatDate(item.created_at)}</span>
            </div>
          ))}
          {history.data?.length === 0 && (
            <div className="p-6 text-center text-xs text-muted-foreground border border-dashed border-[var(--border)] rounded-2xl">
              No evaluations have been submitted yet. Be the first to evaluate this run.
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
