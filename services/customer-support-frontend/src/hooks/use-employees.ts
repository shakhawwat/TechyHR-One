import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { listEmployees } from "@/lib/api/employees";


export function useEmployees(options?: {
  enabled?: boolean;
  page?: number;
  pageSize?: number;
  search?: string;
}) {
  const page = options?.page ?? 1;
  const pageSize = options?.pageSize ?? 50;
  const search = options?.search?.trim() ?? "";
  return useQuery({
    queryKey: ["employees", { page, pageSize, search }],
    queryFn: () => listEmployees({
      page,
      page_size: pageSize,
      search,
    }),
    placeholderData: keepPreviousData,
    staleTime: 45_000,
    enabled: options?.enabled ?? true,
  });
}
