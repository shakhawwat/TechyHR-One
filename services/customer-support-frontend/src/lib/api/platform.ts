import { apiRequest } from "./client";
import type {
  PlatformAccess,
  PlatformOverview,
  PlatformTenantDetail,
  PlatformTenantList,
} from "@/types/domain";


export function getPlatformAccess(): Promise<PlatformAccess> {
  return apiRequest<PlatformAccess>("/platform/access", {
    onUnauthorizedRedirectTo: false,
  });
}


export function getPlatformOverview(): Promise<PlatformOverview> {
  return apiRequest<PlatformOverview>("/platform/overview", {
    onUnauthorizedRedirectTo: false,
  });
}


export function listPlatformTenants(
  query?: {
    page?: number;
    page_size?: number;
    search?: string;
  },
): Promise<PlatformTenantList> {
  return apiRequest<PlatformTenantList>("/platform/tenants", {
    query,
    onUnauthorizedRedirectTo: false,
  });
}


export function getPlatformTenantDetail(
  tenantId: string,
): Promise<PlatformTenantDetail> {
  return apiRequest<PlatformTenantDetail>(`/platform/tenants/${tenantId}`, {
    onUnauthorizedRedirectTo: false,
  });
}
