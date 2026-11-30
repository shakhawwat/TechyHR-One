import { useQuery } from "@tanstack/react-query";

import { listStaffInvitations } from "@/lib/api/staff-invitations";


export function useStaffInvitations(options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: ["staff-invitations"],
    queryFn: listStaffInvitations,
    staleTime: 30_000,
    enabled: options?.enabled ?? true,
  });
}
