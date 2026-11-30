import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api/client";
import type { SupportQueue } from "@/types/domain";

export function useQueues(options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: ["assignments", "queues"],
    queryFn: () => apiRequest<SupportQueue[]>("/assignments/queues"),
    staleTime: 45_000,
    enabled: options?.enabled ?? true,
  });
}
