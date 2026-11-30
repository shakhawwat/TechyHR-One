import { apiRequest } from "@/lib/api/client";
import type {
  TenantContext,
  TenantHandoff,
  WorkspaceCreateResponse,
  WorkspaceOnboarding,
} from "@/types/domain";

export type WorkspaceCreateInput = {
  name: string;
  slug?: string;
};

export async function createWorkspace(
  input: WorkspaceCreateInput,
): Promise<WorkspaceCreateResponse> {
  return apiRequest<WorkspaceCreateResponse>("/workspaces", {
    method: "POST",
    body: {
      name: input.name,
      ...(input.slug ? { slug: input.slug } : {}),
    },
  });
}

export async function getWorkspaceOnboarding(): Promise<WorkspaceOnboarding> {
  return apiRequest<WorkspaceOnboarding>("/onboarding");
}

export async function refreshTenantHandoff(): Promise<TenantHandoff> {
  return apiRequest<TenantHandoff>("/auth/tenant-memberships");
}

export async function refreshTenantContext(
  tenantId: string,
): Promise<TenantContext> {
  return apiRequest<TenantContext>("/auth/tenant-context", {
    headers: { "X-Tenant-ID": tenantId },
  });
}
