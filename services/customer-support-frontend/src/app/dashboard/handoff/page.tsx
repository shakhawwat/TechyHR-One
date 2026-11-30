"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { useAuth } from "@/providers/auth-provider";
import type { HandoffPolicy, HandoffPolicyUpdate, SupportQueue } from "@/types/domain";

const TRIGGERS = [
  ["handoff_on_customer_request", "Customer asks for a person", "Hand the conversation to your team when the customer explicitly requests one."],
  ["handoff_on_tool_failure", "Tool failure", "Escalate when SupGent cannot complete an action safely."],
  ["handoff_on_ai_error", "AI error", "Bring in a person when SupGent hits an AI execution problem."],
  ["handoff_on_approval_required", "Approval required", "Route work to a human when an approval gate needs a decision."],
] as const;

type HandoffForm = Pick<
  HandoffPolicyUpdate,
  | "enabled"
  | "default_queue_id"
  | "handoff_on_customer_request"
  | "handoff_on_tool_failure"
  | "handoff_on_ai_error"
  | "handoff_on_approval_required"
  | "low_confidence_threshold"
  | "notes"
>;

export default function HandoffPage() {
  const queryClient = useQueryClient();
  const { user, role } = useAuth();
  const effectiveRole = role ?? user?.role;
  const canManage = effectiveRole === "administrator";
  const canView = canManage || effectiveRole === "supervisor";
  const [error, setError] = useState<string | null>(null);

  const policy = useQuery({
    queryKey: ["handoff-policy"],
    queryFn: () => apiRequest<HandoffPolicy>("/handoff-policy"),
    enabled: canView,
    staleTime: 20_000,
  });
  const queues = useQuery({
    queryKey: ["queues"],
    queryFn: () => apiRequest<SupportQueue[]>("/assignments/queues"),
    enabled: canView,
    staleTime: 45_000,
  });
  const forbidden = policy.error && isApiError(policy.error) && policy.error.status === 403;

  if (!canView) return <ErrorState title="Forbidden" detail="Handoff policy requires a Supervisor or Administrator role." />;
  if (policy.isLoading || queues.isLoading) return <LoadingSkeleton rows={6} />;
  if (forbidden) return <ErrorState title="Forbidden" detail="This account cannot access handoff policy." />;
  if (policy.isError || queues.isError || !policy.data) {
    return <ErrorState title="Unable to load handoff policy" detail="Handoff policy data could not be loaded." retry={() => { policy.refetch(); queues.refetch(); }} />;
  }

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["handoff-policy"] }),
      queryClient.invalidateQueries({ queryKey: ["onboarding"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard", "command-center"] }),
    ]);
  };

  return (
    <>
      <PageHeader
        eyebrow="Workspace controls"
        title="Human Handoff"
        description="Choose when SupGent should involve your team. The backend remains the authority for runtime behavior."
        onRefresh={() => { policy.refetch(); queues.refetch(); }}
      />
      <div className="space-y-5">
        {error && <div role="alert" className="rounded-xl bg-red-50 p-4 text-sm text-red-800">{error}</div>}
        <section className="panel p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-xl font-extrabold">Effective handoff state</h2>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-muted">{policy.data.reason}</p>
            </div>
            <StatusBadge value={policy.data.ready ? "Configured" : "Needs setup"} />
          </div>
          <dl className="mt-5 grid gap-3 md:grid-cols-3">
            <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Policy</dt><dd className="mt-1 font-bold">{policy.data.enabled ? "Enabled" : "Disabled"}</dd></div>
            <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Default queue</dt><dd className="mt-1 font-bold">{policy.data.default_queue_name ?? "Backend default"}</dd></div>
            <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Low confidence</dt><dd className="mt-1 font-bold">{Math.round(policy.data.low_confidence_threshold * 100)}%</dd></div>
          </dl>
        </section>
        <HandoffPolicyForm key={`${policy.data.id ?? "default"}-${policy.data.configured_at ?? "unconfigured"}`} policy={policy.data} queues={queues.data ?? []} canManage={canManage} onSaved={invalidate} setError={setError} />
      </div>
    </>
  );
}

function HandoffPolicyForm({ policy, queues, canManage, onSaved, setError }: { policy: HandoffPolicy; queues: SupportQueue[]; canManage: boolean; onSaved: () => Promise<void>; setError: (value: string | null) => void }) {
  const [form, setForm] = useState<HandoffForm>({
    enabled: policy.enabled,
    default_queue_id: policy.default_queue_id ?? "",
    handoff_on_customer_request: policy.handoff_on_customer_request,
    handoff_on_tool_failure: policy.handoff_on_tool_failure,
    handoff_on_ai_error: policy.handoff_on_ai_error,
    handoff_on_approval_required: policy.handoff_on_approval_required,
    low_confidence_threshold: policy.low_confidence_threshold,
    notes: policy.notes ?? "",
  });

  const save = useMutation({
    mutationFn: () => apiRequest<HandoffPolicy>("/handoff-policy", {
      method: "PATCH",
      body: {
        ...form,
        default_queue_id: form.default_queue_id || null,
        notes: form.notes || null,
      } satisfies HandoffPolicyUpdate,
    }),
    onSuccess: async () => {
      setError(null);
      await onSaved();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Handoff policy could not be saved."),
  });

  return (
    <section className="panel p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-extrabold">Handoff policy</h2>
          <p className="mt-2 text-sm text-muted">Use clear triggers so SupGent knows when to involve a person.</p>
        </div>
        <label className="flex items-center gap-2 text-sm font-bold">
          <input type="checkbox" disabled={!canManage} checked={form.enabled} onChange={(event) => setForm({ ...form, enabled: event.target.checked })} />
          Handoff enabled
        </label>
      </div>
      <div className="mt-5 grid gap-4">
        <label className="text-sm font-bold">
          Default target queue
          <select className="field mt-2" disabled={!canManage} value={form.default_queue_id ?? ""} onChange={(event) => setForm({ ...form, default_queue_id: event.target.value })}>
            <option value="">Backend default</option>
            {queues.map((queue) => <option key={queue.id} value={queue.id}>{queue.name}</option>)}
          </select>
        </label>
        <div className="grid gap-3 md:grid-cols-2">
          {TRIGGERS.map(([key, label, detail]) => (
            <label key={key} className="rounded-2xl border border-[var(--border)] bg-[var(--surface-2)] p-4">
              <span className="flex items-start gap-3">
                <input type="checkbox" className="mt-1" disabled={!canManage} checked={Boolean(form[key])} onChange={(event) => setForm({ ...form, [key]: event.target.checked })} />
                <span>
                  <span className="font-bold">{label}</span>
                  <span className="mt-1 block text-sm leading-6 text-muted">{detail}</span>
                </span>
              </span>
            </label>
          ))}
        </div>
        <label className="text-sm font-bold">
          Low confidence threshold
          <input className="field mt-2" disabled={!canManage} type="range" min="0" max="1" step="0.05" value={form.low_confidence_threshold} onChange={(event) => setForm({ ...form, low_confidence_threshold: Number(event.target.value) })} />
          <span className="mt-1 block text-xs text-muted">Current threshold: {Math.round(form.low_confidence_threshold * 100)}%. Lower values hand off less often; higher values hand off more often.</span>
        </label>
        <label className="text-sm font-bold">Internal notes<textarea className="field mt-2 min-h-24" disabled={!canManage} value={form.notes ?? ""} onChange={(event) => setForm({ ...form, notes: event.target.value })} /></label>
        {canManage && <button className="button-primary w-fit" disabled={save.isPending} onClick={() => save.mutate()}>{save.isPending ? "Saving..." : "Save changes"}</button>}
      </div>
    </section>
  );
}
