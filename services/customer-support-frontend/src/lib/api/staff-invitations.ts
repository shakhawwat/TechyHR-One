import { apiRequest } from "@/lib/api/client";
import type {
  StaffInvitation,
  StaffInvitationCreateResponse,
  StaffInvitationPreview,
  StaffInvitationResendResponse,
  TenantRole,
} from "@/types/domain";

export type StaffInvitationQueueProvisioning = {
  queue_id: string;
  skill_level: "trainee" | "standard" | "senior" | "specialist";
  responsibility_type: "primary" | "secondary" | "fallback";
  is_active: boolean;
};

export type StaffInvitationCreateRequest = {
  email: string;
  role: TenantRole;
  expires_in_hours?: number;
  support_agent?: {
    availability_status?: "offline" | "available" | "busy" | "away";
    is_assignable?: boolean;
    max_active_assignments?: number | null;
    queue_memberships?: StaffInvitationQueueProvisioning[];
  } | null;
};

export type StaffInvitationExchangeRequest = {
  invitation_token: string;
  full_name?: string | null;
};

export type StaffInvitationExchangeResponse = {
  user_id: string;
  tenant_id: string;
  membership_id: string;
  role: TenantRole;
  invitation_id: string;
};

export function listStaffInvitations(): Promise<StaffInvitation[]> {
  return apiRequest<StaffInvitation[]>("/staff/invitations");
}

export function createStaffInvitation(
  payload: StaffInvitationCreateRequest,
): Promise<StaffInvitationCreateResponse> {
  return apiRequest<StaffInvitationCreateResponse>("/staff/invitations", {
    method: "POST",
    body: payload,
  });
}

export function resendStaffInvitation(
  invitationId: string,
  expiresInHours = 72,
): Promise<StaffInvitationResendResponse> {
  return apiRequest<StaffInvitationResendResponse>(`/staff/invitations/${invitationId}/resend`, {
    method: "POST",
    body: { expires_in_hours: expiresInHours },
  });
}

export function revokeStaffInvitation(invitationId: string): Promise<StaffInvitation> {
  return apiRequest<StaffInvitation>(`/staff/invitations/${invitationId}/revoke`, {
    method: "POST",
  });
}

export function previewStaffInvitation(invitationToken: string): Promise<StaffInvitationPreview> {
  return apiRequest<StaffInvitationPreview>("/staff/invitations/preview", {
    method: "POST",
    auth: false,
    onUnauthorizedRedirectTo: false,
    body: { invitation_token: invitationToken },
  });
}

export async function exchangeStaffInvitation(
  firebaseIdToken: string,
  payload: StaffInvitationExchangeRequest,
): Promise<StaffInvitationExchangeResponse> {
  return apiRequest<StaffInvitationExchangeResponse>("/staff/invitations/exchange", {
    method: "POST",
    authToken: firebaseIdToken,
    onUnauthorizedRedirectTo: false,
    body: payload,
  });
}
