"use client";

import { useQuery } from "@tanstack/react-query";
import { X, Cpu, ClipboardList, ShieldAlert, ArrowRightLeft } from "lucide-react";
import { useState } from "react";
import { Timeline } from "./timeline";
import { JsonViewer } from "@/components/ui/json-viewer";
import { LoadingSkeleton, ErrorState } from "@/components/ui/states";
import { apiRequest } from "@/lib/api/client";
import type { AgentTrace, TraceEvent, TraceStepDetail } from "@/types/domain";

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

export function TraceViewer({ trace }: { trace: AgentTrace }) {
  const [selected, setSelected] = useState<TraceEvent | null>(null);
  const detail = useQuery({
    queryKey: ["trace-step", trace.agent_run_id, selected?.source_id],
    queryFn: () =>
      apiRequest<TraceStepDetail>(`/traces/agent-runs/${trace.agent_run_id}/steps/${selected?.source_id}`),
    enabled: Boolean(selected && selected.source_type === "agent_step"),
    staleTime: 20_000,
  });

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
      {/* Timeline Section */}
      <div className="space-y-4">
        <h2 className="text-xl font-bold tracking-tight text-[var(--fg-primary)]">Business workflow timeline</h2>
        <Timeline events={trace.steps} onSelect={setSelected} />
      </div>

      {/* Right Action Rail / Context Summaries */}
      <aside className="space-y-4">
        {/* Decision Context */}
        <section className="panel p-5 border border-[var(--border)] rounded-2xl bg-[var(--surface)]">
          <h3 className="font-bold text-sm text-[var(--fg-primary)] flex items-center gap-2 mb-3">
            <Cpu size={16} className="text-[var(--accent)]" /> Decision Context
          </h3>
          <div className="text-xs space-y-2 text-muted-foreground">
            <div>
              <span className="font-semibold text-[var(--fg-primary)]">Assessed Intent:</span>{" "}
              {humanizeTerm(trace.decisions?.intent as string)}
            </div>
            <div>
              <span className="font-semibold text-[var(--fg-primary)]">Assessed Risk:</span>{" "}
              {humanizeTerm(trace.decisions?.risk_level as string)}
            </div>
            <div>
              <span className="font-semibold text-[var(--fg-primary)]">Recommended Queue:</span>{" "}
              {humanizeTerm(trace.decisions?.recommended_queue as string)}
            </div>
          </div>
          <details className="mt-4 border-t border-[var(--border)] pt-3">
            <summary className="cursor-pointer text-xs font-bold text-muted hover:text-[var(--accent)] transition-colors select-none">
              View technical data
            </summary>
            <div className="mt-2 text-xs">
              <JsonViewer value={trace.decisions} label="Decisions Raw" />
            </div>
          </details>
        </section>

        {/* Approval Card */}
        {trace.approval && (
          <section className="panel p-5 border border-[var(--border)] rounded-2xl bg-[var(--surface)]">
            <h3 className="font-bold text-sm text-[var(--fg-primary)] flex items-center gap-2 mb-3">
              <ShieldAlert size={16} className="text-amber-500" /> Approval Summary
            </h3>
            <div className="text-xs space-y-2 text-muted-foreground">
              <div>
                <span className="font-semibold text-[var(--fg-primary)]">Approval Required:</span>{" "}
                {trace.approval.requires_approval ? "Yes" : "No"}
              </div>
              <div>
                <span className="font-semibold text-[var(--fg-primary)]">Approval Decision:</span>{" "}
                {(trace.approval.decision as string) || "Pending review"}
              </div>
            </div>
            <details className="mt-4 border-t border-[var(--border)] pt-3">
              <summary className="cursor-pointer text-xs font-bold text-muted hover:text-[var(--accent)] transition-colors select-none">
                View technical data
              </summary>
              <div className="mt-2 text-xs">
                <JsonViewer value={trace.approval} label="Approval Snapshot Raw" />
              </div>
            </details>
          </section>
        )}

        {/* Assignment Card */}
        {trace.assignment && (
          <section className="panel p-5 border border-[var(--border)] rounded-2xl bg-[var(--surface)]">
            <h3 className="font-bold text-sm text-[var(--fg-primary)] flex items-center gap-2 mb-3">
              <ClipboardList size={16} className="text-emerald-500" /> Assignment Status
            </h3>
            <div className="text-xs space-y-2 text-muted-foreground">
              <div>
                <span className="font-semibold text-[var(--fg-primary)]">Assigned Agent ID:</span>{" "}
                {(trace.assignment.assigned_agent_profile_id as string) || "Not assigned"}
              </div>
              <div>
                <span className="font-semibold text-[var(--fg-primary)]">Assignment Method:</span>{" "}
                {(trace.assignment.routing_method as string) || "Automatic"}
              </div>
            </div>
            <details className="mt-4 border-t border-[var(--border)] pt-3">
              <summary className="cursor-pointer text-xs font-bold text-muted hover:text-[var(--accent)] transition-colors select-none">
                View technical data
              </summary>
              <div className="mt-2 text-xs">
                <JsonViewer value={trace.assignment} label="Assignment Snapshot Raw" />
              </div>
            </details>
          </section>
        )}

        {/* Lifecycle Card */}
        {trace.lifecycle && (
          <section className="panel p-5 border border-[var(--border)] rounded-2xl bg-[var(--surface)]">
            <h3 className="font-bold text-sm text-[var(--fg-primary)] flex items-center gap-2 mb-3">
              <ArrowRightLeft size={16} className="text-blue-500" /> Lifecycle Transitions
            </h3>
            <div className="text-xs space-y-2 text-muted-foreground">
              <div>
                <span className="font-semibold text-[var(--fg-primary)]">Source State:</span>{" "}
                {humanizeTerm(trace.lifecycle.source_state as string)}
              </div>
              <div>
                <span className="font-semibold text-[var(--fg-primary)]">Target State:</span>{" "}
                {humanizeTerm(trace.lifecycle.target_state as string)}
              </div>
            </div>
            <details className="mt-4 border-t border-[var(--border)] pt-3">
              <summary className="cursor-pointer text-xs font-bold text-muted hover:text-[var(--accent)] transition-colors select-none">
                View technical data
              </summary>
              <div className="mt-2 text-xs">
                <JsonViewer value={trace.lifecycle} label="Lifecycle Snapshot Raw" />
              </div>
            </details>
          </section>
        )}

        {/* Warnings Card */}
        {(trace.warnings?.length ?? 0) > 0 && (
          <section className="panel border border-amber-300 p-5 bg-amber-50/50 dark:bg-amber-950/20 rounded-2xl">
            <h3 className="font-bold text-sm text-[var(--warning)] flex items-center gap-2 mb-2">
              <ShieldAlert size={16} /> Trace warnings
            </h3>
            <ul className="space-y-1.5 text-xs text-muted-foreground">
              {(trace.warnings ?? []).map((warning) => (
                <li key={warning} className="flex items-start gap-1">
                  <span>•</span>
                  <span>{warning}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </aside>

      {/* Selected Step Drawer modal */}
      {selected && (
        <div className="fixed inset-0 z-[70] flex justify-end">
          <button className="absolute inset-0 bg-black/40" onClick={() => setSelected(null)} aria-label="Close step detail" />
          <aside
            role="dialog"
            aria-modal="true"
            aria-label="Agent step details"
            className="relative h-full w-full max-w-2xl overflow-y-auto bg-[var(--surface)] p-5 shadow-2xl sm:p-7 border-l border-[var(--border)]"
          >
            <div className="mb-6 flex items-start justify-between">
              <div>
                <p className="eyebrow">Step {selected.sequence}</p>
                <h2 className="mt-1 text-2xl font-extrabold text-[var(--fg-primary)]">
                  {humanizeTerm(selected.title)}
                </h2>
              </div>
              <button className="icon-button" onClick={() => setSelected(null)} aria-label="Close detail">
                <X />
              </button>
            </div>
            {detail.isLoading ? (
              <LoadingSkeleton />
            ) : detail.isError ? (
              <ErrorState detail="The selected event is not backed by an agent-step detail endpoint." />
            ) : detail.data ? (
              <div className="space-y-4">
                <details className="panel p-4 border border-[var(--border)] rounded-xl" open>
                  <summary className="cursor-pointer font-bold text-sm text-[var(--fg-primary)] select-none">
                    Safe input references
                  </summary>
                  <div className="mt-3 text-xs">
                    <JsonViewer value={detail.data.input_json} label="Input JSON" />
                  </div>
                </details>
                <details className="panel p-4 border border-[var(--border)] rounded-xl" open>
                  <summary className="cursor-pointer font-bold text-sm text-[var(--fg-primary)] select-none">
                    Structured output
                  </summary>
                  <div className="mt-3 text-xs">
                    <JsonViewer value={detail.data.output_json} label="Output JSON" />
                  </div>
                </details>
                <details className="panel p-4 border border-[var(--border)] rounded-xl">
                  <summary className="cursor-pointer font-bold text-sm text-[var(--fg-primary)] select-none">
                    Step Metadata
                  </summary>
                  <div className="mt-3 text-xs">
                    <JsonViewer value={detail.data.step.metadata_json} label="Metadata JSON" />
                  </div>
                </details>
              </div>
            ) : (
              <JsonViewer value={selected} label="Timeline event" />
            )}
          </aside>
        </div>
      )}
    </div>
  );
}
