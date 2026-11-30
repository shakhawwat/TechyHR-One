import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api/client";
import type { SupportAgentProfile } from "@/types/domain";

export function useAgents(options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: ["assignments", "agents"],
    queryFn: () => apiRequest<SupportAgentProfile[]>("/assignments/agents"),
    staleTime: 45_000,
    enabled: options?.enabled ?? true,
  });
}

export function useAgent(agentProfileId: string, options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: ["assignments", "agents", agentProfileId],
    queryFn: () => apiRequest<SupportAgentProfile>(`/assignments/agents/${agentProfileId}`),
    staleTime: 45_000,
    enabled: options?.enabled ?? true,
  });
}
