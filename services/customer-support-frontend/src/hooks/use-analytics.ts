"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api/client";
import type {
  AgentMetrics, AgentRunMetrics, AnalyticsOverview, ApprovalMetrics, MemoryMetrics,
  QueueMetrics, SafetyMetrics, SlaMetrics, TicketMetrics,
} from "@/types/domain";

export type DateWindow = { start_at?: string; end_at?: string };

export function useDashboardAnalytics(window: DateWindow, options?: { enabled?: boolean }) {
  const isEnabled = options?.enabled ?? true;
  return useQueries({
    queries: [
      { queryKey: ["analytics", "overview", window], queryFn: () => apiRequest<AnalyticsOverview>("/analytics/overview", { query: window }), staleTime: 45_000, enabled: isEnabled },
      { queryKey: ["analytics", "tickets", window], queryFn: () => apiRequest<TicketMetrics>("/analytics/tickets", { query: window }), staleTime: 45_000, enabled: isEnabled },
      { queryKey: ["analytics", "agent-runs", window], queryFn: () => apiRequest<AgentRunMetrics>("/analytics/agent-runs", { query: window }), staleTime: 45_000, enabled: isEnabled },
      { queryKey: ["analytics", "approvals", window], queryFn: () => apiRequest<ApprovalMetrics>("/analytics/approvals", { query: window }), staleTime: 45_000, enabled: isEnabled },
      { queryKey: ["analytics", "sla", window], queryFn: () => apiRequest<SlaMetrics>("/analytics/sla", { query: window }), staleTime: 45_000, enabled: isEnabled },
    ],
  });
}

export function useAnalytics<T>(name: string, window?: DateWindow, options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: ["analytics", name, window],
    queryFn: () => apiRequest<T>(`/analytics/${name}`, { query: window }),
    staleTime: 45_000,
    enabled: options?.enabled ?? true,
  });
}

export const analyticsTypes = {} as {
  queue: QueueMetrics;
  agent: AgentMetrics;
  safety: SafetyMetrics;
  memory: MemoryMetrics;
};
