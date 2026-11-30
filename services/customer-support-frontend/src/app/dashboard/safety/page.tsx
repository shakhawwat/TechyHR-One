"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { humanize } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type {
  ActionPolicy,
  ActionPolicyUpdate,
  Entitlement,
  WorkspaceAIConfiguration,
  WorkspaceAIConfigurationUpdate,
  WorkspaceAISettings,
  WorkspaceAISettingsUpdate,
} from "@/types/domain";

const AUTONOMY = {
  suggest_only: ["Suggest only", "SupGent recommends next steps only."],
  draft: ["Draft", "SupGent prepares drafts for review."],
  approval_gated: ["Approval required", "SupGent waits for approval before customer-impacting action."],
  autonomous: ["Autonomous", "SupGent can execute allowed actions automatically."],
} as const;

type Autonomy = keyof typeof AUTONOMY;

function autonomyLabel(value?: string | null) {
  return value && value in AUTONOMY ? AUTONOMY[value as Autonomy][0] : humanize(value);
}

export default function SafetyPage() {
  const queryClient = useQueryClient();
  const { user, role } = useAuth();
  const effectiveRole = role ?? user?.role;
  const canManage = effectiveRole === "administrator";
  const canView = canManage || effectiveRole === "supervisor";
  const [error, setError] = useState<string | null>(null);

  const ai = useQuery({
    queryKey: ["ai-configuration"],
    queryFn: () => apiRequest<WorkspaceAISettings>("/ai/configuration"),
    enabled: canView,
    staleTime: 20_000,
  });
  const master = useQuery({
    queryKey: ["workspace-ai-configuration"],
    queryFn: () => apiRequest<WorkspaceAIConfiguration>("/workspace/ai-configuration"),
    enabled: canView,
    staleTime: 20_000,
  });
  const policies = useQuery({
    queryKey: ["ai-action-policies"],
    queryFn: () => apiRequest<ActionPolicy[]>("/ai/action-policies"),
    enabled: canView,
    staleTime: 20_000,
  });
  const entitlements = useQuery({
    queryKey: ["entitlements"],
    queryFn: () => apiRequest<Entitlement>("/entitlements"),
    enabled: canView,
    staleTime: 45_000,
  });
  const forbidden = ai.error && isApiError(ai.error) && ai.error.status === 403;

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["ai-configuration"] }),
      queryClient.invalidateQueries({ queryKey: ["workspace-ai-configuration"] }),
      queryClient.invalidateQueries({ queryKey: ["ai-action-policies"] }),
      queryClient.invalidateQueries({ queryKey: ["onboarding"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard", "command-center"] }),
    ]);
  };

  const toggleMaster = useMutation({
    mutationFn: (enabled: boolean) =>
      apiRequest<WorkspaceAIConfiguration>("/workspace/ai-configuration", {
        method: "PATCH",
        body: { ai_enabled: enabled } satisfies WorkspaceAIConfigurationUpdate,
      }),
    onSuccess: async () => {
      setError(null);
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Workspace AI state could not be updated."),
  });

  if (!canView) return <ErrorState title="Forbidden" detail="AI Controls require a Supervisor or Administrator role." />;
  if (ai.isLoading || master.isLoading || policies.isLoading || entitlements.isLoading) return <LoadingSkeleton rows={7} />;
  if (forbidden) return <ErrorState title="Forbidden" detail="This account cannot access AI Controls." />;
  if (ai.isError || master.isError || policies.isError) {
    return <ErrorState title="Unable to load AI Controls" detail="AI control settings could not be loaded." retry={() => { ai.refetch(); master.refetch(); policies.refetch(); }} />;
  }

  return (
    <>
      <PageHeader
        eyebrow="Workspace controls"
        title="AI Controls"
        description="Manage SupGent AI master state, default behavior, and action-level autonomy without exposing prompts or internals."
        onRefresh={() => { ai.refetch(); master.refetch(); policies.refetch(); entitlements.refetch(); }}
      />
      <div className="space-y-5">
        {error && <div role="alert" className="rounded-xl bg-red-50 p-4 text-sm text-red-800">{error}</div>}
        <section className="panel p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-xl font-extrabold">SupGent AI</h2>
              <p className="mt-2 text-sm leading-6 text-muted">Pausing AI stops AI handling at the workspace level. Runtime eligibility still remains backend-authoritative.</p>
              {master.data?.blocking_reason && <p className="mt-2 text-sm text-muted">{master.data.blocking_reason}</p>}
            </div>
            <div className="flex items-center gap-3">
              <StatusBadge value={master.data?.ai_enabled ? "Live" : "Paused"} />
              {canManage && <button className="button-primary" disabled={toggleMaster.isPending} onClick={() => toggleMaster.mutate(!master.data?.ai_enabled)}>{master.data?.ai_enabled ? "Pause AI" : "Resume AI"}</button>}
            </div>
          </div>
        </section>
        {ai.data && <DefaultAISettings key={`${ai.data.id ?? "default"}-${ai.data.configured_at ?? "unconfigured"}`} ai={ai.data} canManage={canManage} onSaved={invalidate} setError={setError} />}
        <ActionPolicies policies={policies.data ?? []} canManage={canManage} onSaved={invalidate} setError={setError} entitlements={entitlements.data} />
      </div>
    </>
  );
}

function DefaultAISettings({ ai, canManage, onSaved, setError }: { ai: WorkspaceAISettings; canManage: boolean; onSaved: () => Promise<void>; setError: (value: string | null) => void }) {
  const [form, setForm] = useState({
    display_name: ai.display_name,
    enabled_for_new_conversations: ai.enabled_for_new_conversations,
    default_autonomy_level: ai.default_autonomy_level,
    tone: ai.tone,
    primary_language: ai.primary_language,
    response_style: ai.response_style,
    require_citations_when_available: ai.require_citations_when_available,
    allow_proactive_messages: ai.allow_proactive_messages,
    max_runtime_seconds: ai.max_runtime_seconds,
    max_tool_iterations: ai.max_tool_iterations,
  });

  const save = useMutation({
    mutationFn: () => apiRequest<WorkspaceAISettings>("/ai/configuration", {
      method: "PATCH",
      body: form satisfies WorkspaceAISettingsUpdate,
    }),
    onSuccess: async () => {
      setError(null);
      await onSaved();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Default AI settings could not be saved."),
  });

  return (
    <section className="panel p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-extrabold">Default AI behavior</h2>
          <p className="mt-2 text-sm text-muted">{ai.reason}</p>
        </div>
        <StatusBadge value={ai.ready ? "Configured" : "Needs setup"} />
      </div>
      <div className="mt-5 grid gap-4 md:grid-cols-2">
        <label className="text-sm font-bold">Display name<input className="field mt-2" disabled={!canManage} value={form.display_name} onChange={(event) => setForm({ ...form, display_name: event.target.value })} /></label>
        <label className="text-sm font-bold">Default autonomy<select className="field mt-2" disabled={!canManage} value={form.default_autonomy_level} onChange={(event) => setForm({ ...form, default_autonomy_level: event.target.value as Autonomy })}>{Object.entries(AUTONOMY).map(([value, [label]]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <div className="rounded-2xl bg-[var(--surface-2)] p-4 md:col-span-2"><p className="font-bold">{autonomyLabel(form.default_autonomy_level)}</p><p className="mt-1 text-sm text-muted">{AUTONOMY[form.default_autonomy_level as Autonomy][1]}</p></div>
        <label className="text-sm font-bold">Tone<input className="field mt-2" disabled={!canManage} value={form.tone} onChange={(event) => setForm({ ...form, tone: event.target.value })} /></label>
        <label className="text-sm font-bold">Primary language<input className="field mt-2" disabled={!canManage} value={form.primary_language} onChange={(event) => setForm({ ...form, primary_language: event.target.value })} /></label>
        <label className="text-sm font-bold md:col-span-2">Response style<input className="field mt-2" disabled={!canManage} value={form.response_style} onChange={(event) => setForm({ ...form, response_style: event.target.value })} /></label>
        <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" disabled={!canManage} checked={form.enabled_for_new_conversations} onChange={(event) => setForm({ ...form, enabled_for_new_conversations: event.target.checked })} /> Enabled for new conversations</label>
        <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" disabled={!canManage} checked={form.require_citations_when_available} onChange={(event) => setForm({ ...form, require_citations_when_available: event.target.checked })} /> Require citations when available</label>
        <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" disabled={!canManage} checked={form.allow_proactive_messages} onChange={(event) => setForm({ ...form, allow_proactive_messages: event.target.checked })} /> Allow proactive messages</label>
        <details className="rounded-2xl border border-[var(--border)] bg-[var(--surface-2)] p-4 md:col-span-2">
          <summary className="cursor-pointer font-bold">Advanced behavior limits</summary>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <label className="text-sm font-bold">Max runtime seconds<input className="field mt-2" disabled={!canManage} type="number" value={form.max_runtime_seconds} onChange={(event) => setForm({ ...form, max_runtime_seconds: Number(event.target.value) })} /></label>
            <label className="text-sm font-bold">Max tool iterations<input className="field mt-2" disabled={!canManage} type="number" value={form.max_tool_iterations} onChange={(event) => setForm({ ...form, max_tool_iterations: Number(event.target.value) })} /></label>
          </div>
        </details>
      </div>
      {canManage && <button className="button-primary mt-5" disabled={save.isPending} onClick={() => save.mutate()}>{save.isPending ? "Saving..." : "Save changes"}</button>}
    </section>
  );
}

function ActionPolicies({ policies, canManage, onSaved, setError, entitlements }: { policies: ActionPolicy[]; canManage: boolean; onSaved: () => Promise<void>; setError: (value: string | null) => void; entitlements?: Entitlement }) {
  const update = useMutation({
    mutationFn: ({ policy, autonomy }: { policy: ActionPolicy; autonomy: Autonomy }) =>
      apiRequest<ActionPolicy>(`/ai/action-policies/${policy.action_type}`, {
        method: "PATCH",
        body: {
          autonomy_level: autonomy,
          is_enabled: policy.is_enabled,
          approval_required: policy.approval_required,
          approval_threshold: policy.approval_threshold,
        } satisfies ActionPolicyUpdate,
      }),
    onSuccess: async () => {
      setError(null);
      await onSaved();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Action policy could not be updated."),
  });

  return (
    <section className="panel p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-extrabold">Action-level autonomy</h2>
          <p className="mt-2 text-sm text-muted">These are configuration choices, not guaranteed runtime eligibility. Backend policy and entitlements still apply.</p>
          {entitlements && <p className="mt-1 text-xs font-bold uppercase text-muted">{humanize(entitlements.plan)} · {humanize(entitlements.status)}</p>}
        </div>
      </div>
      {policies.length === 0 ? (
        <EmptyState title="No configurable policies available" detail="Action policy controls will appear when the backend returns them." />
      ) : (
        <div className="mt-5 overflow-x-auto">
          <table>
            <thead><tr><th>Action</th><th>Current autonomy</th><th>Approval behavior</th><th>Availability</th><th>Change</th></tr></thead>
            <tbody>
              {policies.map((policy) => (
                <tr key={policy.action_type}>
                  <td className="font-bold">{humanize(policy.action_type)}</td>
                  <td>{autonomyLabel(policy.effective_autonomy_level)}</td>
                  <td>{policy.approval_required ? "Approval required" : "No approval requirement configured"}</td>
                  <td>{policy.effective_enabled ? "Available" : policy.reason}</td>
                  <td>
                    <select className="field h-10 min-h-0" disabled={!canManage || update.isPending} value={policy.autonomy_level} onChange={(event) => update.mutate({ policy, autonomy: event.target.value as Autonomy })}>
                      {Object.entries(AUTONOMY).map(([value, [label]]) => <option key={value} value={value}>{label}</option>)}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
