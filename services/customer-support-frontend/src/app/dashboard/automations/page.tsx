"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { formatDate } from "@/lib/utils";

interface AutomationRule {
  id: string;
  name: string;
  description: string | null;
  trigger_type: string;
  conditions: Record<string, any>;
  actions: Array<Record<string, any>>;
  priority: number;
  is_active: boolean;
  version: number;
  created_at: string;
}

interface AutomationExecution {
  id: string;
  rule_id: string;
  trigger_type: string;
  status: string;
  evaluated_conditions: Record<string, any>;
  executed_actions: Array<Record<string, any>>;
  error_message: string | null;
  created_at: string;
}

export default function AutomationBuilderPage() {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<"rules" | "executions" | "simulator">("rules");
  const [simTrigger, setSimTrigger] = useState("message_received");
  const [simPayload, setSimPayload] = useState('{\n  "channel": "whatsapp",\n  "message_body": "What is the status of order ORD-5501?",\n  "intent": "order_tracking"\n}');
  const [simResult, setSimResult] = useState<any>(null);

  const rules = useQuery({
    queryKey: ["automation-rules"],
    queryFn: () => apiRequest<AutomationRule[]>("/automations/rules"),
    staleTime: 10_000,
  });

  const executions = useQuery({
    queryKey: ["automation-executions"],
    queryFn: () => apiRequest<AutomationExecution[]>("/automations/executions"),
    enabled: activeTab === "executions",
    staleTime: 5_000,
  });

  const runSimulation = useMutation({
    mutationFn: (body: any) =>
      apiRequest("/automations/simulate", {
        method: "POST",
        body,
      }),
    onSuccess: (data) => {
      setSimResult(data);
    },
    onError: (err: any) => {
      alert("Simulation failed: " + (err.message || "Unknown error"));
    },
  });

  const handleSimulate = () => {
    try {
      const parsed = JSON.parse(simPayload);
      runSimulation.mutate({
        trigger_type: simTrigger,
        trigger_payload: parsed,
      });
    } catch (e: any) {
      alert("Invalid JSON payload: " + e.message);
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="Workflow Automation"
        title="Automation Builder"
        description="Visual rule engine for multi-channel triggers, conditions, and automated actions with simulation, execution logs, and recursion protection."
        onRefresh={() => {
          rules.refetch();
          if (activeTab === "executions") executions.refetch();
        }}
      />

      <div className="space-y-6">
        <div className="flex border-b border-[var(--border)]">
          <button
            onClick={() => setActiveTab("rules")}
            className={`border-b-2 px-4 py-2.5 text-xs font-bold transition ${
              activeTab === "rules"
                ? "border-[#16C2FF] text-[#16C2FF]"
                : "border-transparent text-muted hover:text-foreground"
            }`}
          >
            Active Rules ({rules.data?.length || 0})
          </button>
          <button
            onClick={() => setActiveTab("simulator")}
            className={`border-b-2 px-4 py-2.5 text-xs font-bold transition ${
              activeTab === "simulator"
                ? "border-[#16C2FF] text-[#16C2FF]"
                : "border-transparent text-muted hover:text-foreground"
            }`}
          >
            Rule Simulator
          </button>
          <button
            onClick={() => setActiveTab("executions")}
            className={`border-b-2 px-4 py-2.5 text-xs font-bold transition ${
              activeTab === "executions"
                ? "border-[#16C2FF] text-[#16C2FF]"
                : "border-transparent text-muted hover:text-foreground"
            }`}
          >
            Execution History
          </button>
        </div>

        {activeTab === "rules" && (
          <div className="space-y-4">
            {rules.isLoading && <LoadingSkeleton />}
            {rules.isError && <ErrorState title="Failed to load rules" detail="Could not load automation rules." />}
            {rules.data && rules.data.length === 0 && (
              <EmptyState title="No automation rules defined" detail="Create rules to automate channel replies, ticketing, and escalations." />
            )}
            {rules.data && (
              <div className="grid gap-4">
                {rules.data.map((rule) => (
                  <article key={rule.id} className="panel p-5">
                    <div className="flex items-start justify-between">
                      <div>
                        <div className="flex items-center gap-2">
                          <StatusBadge value={rule.is_active ? "Active" : "Disabled"} />
                          <span className="rounded-full bg-[var(--surface-2)] px-2 py-0.5 text-xs font-mono font-bold text-[#16C2FF]">
                            Trigger: {rule.trigger_type}
                          </span>
                          <span className="text-xs text-muted">v{rule.version} · Priority {rule.priority}</span>
                        </div>
                        <h2 className="mt-2 text-lg font-bold">{rule.name}</h2>
                        <p className="mt-1 text-xs text-muted">{rule.description || "No description provided."}</p>
                      </div>
                    </div>

                    <div className="mt-4 grid gap-3 md:grid-cols-2">
                      <div className="rounded-xl bg-[var(--surface-2)] p-3 text-xs">
                        <span className="font-bold uppercase tracking-wider text-muted">Conditions (IF)</span>
                        <pre className="mt-1 overflow-x-auto font-mono text-[11px] text-foreground">
                          {JSON.stringify(rule.conditions, null, 2)}
                        </pre>
                      </div>
                      <div className="rounded-xl bg-[var(--surface-2)] p-3 text-xs">
                        <span className="font-bold uppercase tracking-wider text-muted">Actions (THEN)</span>
                        <pre className="mt-1 overflow-x-auto font-mono text-[11px] text-foreground">
                          {JSON.stringify(rule.actions, null, 2)}
                        </pre>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === "simulator" && (
          <div className="panel space-y-4 p-5">
            <h3 className="text-base font-bold">Simulate Automation Rule Execution</h3>
            <p className="text-xs text-muted">
              Test rule condition matching and action preview without triggering live side-effects or external notifications.
            </p>
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="text-xs font-bold uppercase text-muted">Trigger Type</label>
                <select
                  value={simTrigger}
                  onChange={(e) => setSimTrigger(e.target.value)}
                  className="field mt-1 h-9 w-full text-xs"
                >
                  <option value="message_received">message_received</option>
                  <option value="ticket_created">ticket_created</option>
                  <option value="order_created">order_created</option>
                  <option value="shipment_status_changed">shipment_status_changed</option>
                </select>

                <label className="mt-3 block text-xs font-bold uppercase text-muted">Payload (JSON)</label>
                <textarea
                  rows={8}
                  value={simPayload}
                  onChange={(e) => setSimPayload(e.target.value)}
                  className="field mt-1 w-full font-mono text-xs"
                />

                <button
                  disabled={runSimulation.isPending}
                  onClick={handleSimulate}
                  className="button-primary mt-3"
                >
                  {runSimulation.isPending ? "Simulating..." : "Run Simulation"}
                </button>
              </div>

              <div>
                <label className="text-xs font-bold uppercase text-muted">Simulation Output</label>
                <div className="mt-1 min-h-[220px] rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-3">
                  {simResult ? (
                    <pre className="overflow-x-auto font-mono text-xs text-foreground">
                      {JSON.stringify(simResult, null, 2)}
                    </pre>
                  ) : (
                    <div className="text-xs text-muted">Click "Run Simulation" to inspect evaluation output.</div>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {activeTab === "executions" && (
          <div className="space-y-4">
            {executions.isLoading && <LoadingSkeleton />}
            {executions.data && executions.data.length === 0 && (
              <EmptyState title="No execution logs" detail="Executions will appear here when automation rules fire." />
            )}
            {executions.data && executions.data.length > 0 && (
              <div className="overflow-x-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)]">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[var(--border)] bg-[var(--surface-2)] text-muted uppercase">
                    <tr>
                      <th className="p-3">Time</th>
                      <th className="p-3">Trigger</th>
                      <th className="p-3">Status</th>
                      <th className="p-3">Actions Executed</th>
                      <th className="p-3">Error</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)] font-medium">
                    {executions.data.map((ex) => (
                      <tr key={ex.id}>
                        <td className="p-3 text-muted">{formatDate(ex.created_at)}</td>
                        <td className="p-3 font-mono font-bold">{ex.trigger_type}</td>
                        <td className="p-3">
                          <StatusBadge value={ex.status} />
                        </td>
                        <td className="p-3 text-[11px]">
                          {ex.executed_actions.map((a: any, i: number) => a.type || a.action || "action").join(", ") || "None"}
                        </td>
                        <td className="p-3 text-red-400">{ex.error_message || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </>
  );
}
