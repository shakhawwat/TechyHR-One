import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "@/lib/api/client";
import type { CommandCenter } from "@/types/domain";

export type CommandCenterWindow = {
  start_at?: string;
  end_at?: string;
};

export const commandCenterQueryKey = (window?: CommandCenterWindow) => [
  "dashboard",
  "command-center",
  window?.start_at ?? null,
  window?.end_at ?? null,
] as const;

export function useCommandCenter(window?: CommandCenterWindow) {
  return useQuery({
    queryKey: commandCenterQueryKey(window),
    queryFn: () =>
      apiRequest<CommandCenter>("/dashboard/command-center", {
        query: window,
      }),
    staleTime: 30_000,
  });
}
