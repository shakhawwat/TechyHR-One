"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api/client";
import { LoadingSkeleton, ErrorState } from "@/components/ui/states";
import type { components } from "@/types/api.generated";
import { humanize } from "@/lib/utils";
import { useQueues } from "@/hooks/use-queues";

type SupportAgentProfileRead = components["schemas"]["SupportAgentProfileRead"];

export function AgentConfig() {
  const queryClient = useQueryClient();
  const { data: agents, isLoading, isError, refetch } = useQuery({
    queryKey: ["assignments", "agents"],
    queryFn: () => apiRequest<SupportAgentProfileRead[]>("/assignments/agents"),
  });

  const { data: queues = [] } = useQueues();

  const [selectedAgent, setSelectedAgent] = useState<SupportAgentProfileRead | null>(null);
  const [selectedQueueId, setSelectedQueueId] = useState<string>("");

  const hasPrimary = selectedAgent?.queue_memberships?.some(m => m.responsibility_type === "primary") ?? false;
  const isAtMaxSpecialties = (selectedAgent?.queue_memberships?.length ?? 0) >= 3;
  const selectedQueue = queues?.find(q => q.id === selectedQueueId);
  const isSensitiveQueue = selectedQueue && ["fraud_review", "payment_risk", "account_security", "vip_support"].includes(selectedQueue.name as string);

  const addMembership = useMutation({
    mutationFn: (data: { agent_profile_id: string; queue_id: string; responsibility_type: string; skill_level: string }) =>
      apiRequest(`/assignments/agents/${data.agent_profile_id}/queues`, {
        method: "POST",
        body: {
          queue_id: data.queue_id,
          responsibility_type: data.responsibility_type,
          skill_level: data.skill_level,
          is_active: true,
        },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["assignments", "agents"] });
    },
  });

  const removeMembership = useMutation({
    mutationFn: (data: { agent_profile_id: string; queue_id: string }) =>
      apiRequest(`/assignments/agents/${data.agent_profile_id}/queues/${data.queue_id}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["assignments", "agents"] });
    },
  });

  if (isLoading) return <LoadingSkeleton />;
  if (isError) return <ErrorState retry={refetch} />;

  return (
    <div className="mt-8 space-y-4">
      <h2 className="text-lg font-extrabold">Agent Specialties Configuration</h2>
      <div className="grid gap-4 md:grid-cols-2">
        {/* Agent List */}
        <div className="rounded-xl border border-border bg-panel p-4 shadow-sm">
          <h3 className="mb-4 font-bold text-foreground">Agents</h3>
          <div className="max-h-[34rem] space-y-2 overflow-y-auto pr-2">
            {agents?.map(agent => (
              <div 
                key={agent.id} 
                onClick={() => setSelectedAgent(agent)}
                className={`cursor-pointer rounded-lg border p-3 transition ${selectedAgent?.id === agent.id ? "border-accent bg-accent-soft" : "border-border bg-panel-soft hover:bg-accent-soft/60"}`}
              >
                <div className="font-semibold">{agent.user_full_name}</div>
                <div className="text-xs text-muted">{humanize(agent.user_role)}</div>
                <div className="mt-2 text-xs">
                  {agent.queue_memberships?.length || 0} / 3 specialties assigned
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Configuration Panel */}
        <div className="rounded-xl border border-border bg-panel p-4 shadow-sm">
          <h3 className="mb-4 font-bold text-foreground">
            {selectedAgent ? `Configure ${selectedAgent.user_full_name}` : "Select an agent"}
          </h3>
          {selectedAgent && (
            <div className="space-y-6">
              <div>
                <h4 className="mb-2 text-sm font-semibold text-muted">Current Specialties</h4>
                {selectedAgent.queue_memberships?.length === 0 && (
                  <p className="text-sm text-muted">No specialties assigned.</p>
                )}
                <div className="space-y-2">
                  {selectedAgent.queue_memberships?.map(membership => (
                    <div key={membership.id} className="flex items-center justify-between rounded bg-panel-soft p-2 text-sm">
                      <div>
                        <div className="font-medium text-accent">{membership.queue_name}</div>
                        <div className="text-xs text-muted">
                          {humanize(membership.responsibility_type)} • {humanize(membership.skill_level)}
                        </div>
                      </div>
                      <button 
                        onClick={() => removeMembership.mutate({ agent_profile_id: selectedAgent.id, queue_id: membership.queue_id })}
                        className="text-red-400 hover:text-red-300"
                        disabled={removeMembership.isPending}
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="border-t border-border pt-4">
                <h4 className="mb-2 text-sm font-semibold text-muted">Assign New Specialty</h4>
                {isAtMaxSpecialties ? (
                  <p className="text-sm text-red-400">This agent has reached the maximum of 3 active specialties.</p>
                ) : (
                  <form 
                    onSubmit={(e) => {
                      e.preventDefault();
                      const formData = new FormData(e.currentTarget);
                      addMembership.mutate({
                        agent_profile_id: selectedAgent.id,
                        queue_id: formData.get("queue_id") as string,
                        responsibility_type: formData.get("responsibility_type") as string,
                        skill_level: formData.get("skill_level") as string,
                      });
                      setSelectedQueueId("");
                    }}
                    className="space-y-3"
                  >
                    <select 
                      name="queue_id" 
                      className="field w-full" 
                      required
                      value={selectedQueueId}
                      onChange={e => setSelectedQueueId(e.target.value)}
                    >
                      <option value="">Select queue...</option>
                      {queues?.filter(q => !selectedAgent.queue_memberships?.some(m => m.queue_id === q.id)).map(q => (
                        <option key={q.id as string} value={q.id as string}>{q.display_name as string}</option>
                      ))}
                    </select>
                    
                    <div className="grid grid-cols-2 gap-3">
                      <select name="responsibility_type" className="field w-full" required defaultValue={hasPrimary ? "secondary" : "primary"}>
                        {!hasPrimary && <option value="primary">Primary</option>}
                        <option value="secondary">Secondary</option>
                        {!isSensitiveQueue && <option value="fallback">Fallback</option>}
                      </select>

                      <select name="skill_level" className="field w-full" required defaultValue="standard">
                        <option value="trainee">Trainee</option>
                        <option value="standard">Standard</option>
                        <option value="senior">Senior</option>
                        <option value="specialist">Specialist</option>
                      </select>
                    </div>
                    
                    <button 
                      type="submit" 
                      className="button w-full justify-center bg-[#39a785] text-[#071510] hover:bg-[#62d2af] disabled:opacity-50"
                      disabled={addMembership.isPending || !selectedQueueId}
                    >
                      Assign Specialty
                    </button>
                  </form>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
