"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api/client";
import type { SupervisorDashboard } from "@/types/domain";

export type SupervisorDashboardParams = {
  start_at?: string | null;
  end_at?: string | null;
};

export const supervisorDashboardQueryKey = (params: SupervisorDashboardParams = {}) => [
  "dashboard",
  "supervisor",
  params.start_at ?? null,
  params.end_at ?? null,
];

export function useSupervisorDashboard(
  params: SupervisorDashboardParams = {},
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: supervisorDashboardQueryKey(params),
    queryFn: () => apiRequest<SupervisorDashboard>("/dashboard/supervisor", { query: params }),
    enabled: options.enabled ?? true,
    placeholderData: keepPreviousData,
    retry: false,
    staleTime: 30_000,
  });
}
