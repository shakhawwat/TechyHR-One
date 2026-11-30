import { apiRequest } from "@/lib/api/client";
import type { Employee, EmployeeListResponse, TenantRole } from "@/types/domain";


export type EmployeeUpdateRequest = {
  role?: TenantRole | null;
  is_active?: boolean | null;
};

export type EmployeeListParams = {
  page?: number;
  page_size?: number;
  search?: string;
};

export function listEmployees(
  params: EmployeeListParams = {},
): Promise<EmployeeListResponse> {
  return apiRequest<EmployeeListResponse>("/employees", {
    query: {
      page: params.page,
      page_size: params.page_size,
      search: params.search,
    },
  });
}


export function updateEmployee(
  membershipId: string,
  payload: EmployeeUpdateRequest,
): Promise<Employee> {
  return apiRequest<Employee>(`/employees/${membershipId}`, {
    method: "PATCH",
    body: payload,
  });
}
