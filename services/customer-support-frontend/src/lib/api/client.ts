import { env } from "@/config/env";
import {
  customerTokenStore,
  redirectToLogin,
  redirectToPath,
  tenantContextStore,
  tokenStore,
} from "./auth";
import { ApiError } from "./errors";
import type {
  CustomerConversation,
  CustomerFeedbackDeclineResult,
  CustomerFollowUpResult,
  CustomerPortalClaimExchangeResponse,
  CustomerMessage,
  CustomerResolutionConfirmationResult,
  CustomerTicketDetail,
  CustomerTicketListResponse,
  SupportRequestCreate,
  SupportIntakeEvaluateRead,
  SupportIntakeEvaluateRequest,
  SupportRequestRead,
  TicketResponseDraft,
  TicketResponseSendResult,
  TicketResponseValidationResult,
} from "@/types/domain";

type QueryValue = string | number | boolean | null | undefined;

type ApiOptions = Omit<RequestInit, "body"> & {
  body?: unknown;
  query?: Record<string, QueryValue>;
  auth?: boolean;
  authToken?: string | null;
  onUnauthorizedRedirectTo?: string | false;
};

function buildUrl(path: string, query?: Record<string, QueryValue>) {
  const base = env.apiBaseUrl.startsWith('http')
    ? env.apiBaseUrl
    : (typeof window !== 'undefined' ? window.location.origin + env.apiBaseUrl : 'http://127.0.0.1:8000');
  const cleanPath = path.replace(/^\/+/, '');
  const url = new URL(cleanPath, base.endsWith('/') ? base : base + '/');
  Object.entries(query ?? {}).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== '') {
      url.searchParams.set(key, String(value));
    }
  });
  return url.toString();
}

async function safeJson(response: Response): Promise<unknown> {
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) return null;
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function messageFrom(payload: unknown, fallback: string) {
  if (!payload || typeof payload !== "object") return fallback;
  const obj = payload as Record<string, unknown>;
  const detail = obj.detail;
  if (typeof detail === "string") return detail;
  if (typeof obj.message === "string") return obj.message;
  if (Array.isArray(detail)) {
    return detail
      .map((item) =>
        typeof item === "object" && item && "msg" in item
          ? String((item as { msg: unknown }).msg)
          : "Invalid value",
      )
      .join("; ");
  }
  return fallback;
}

export async function apiRequest<T>(path: string, options: ApiOptions = {}): Promise<T> {
  const token = options.authToken ?? tokenStore.get();
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body !== undefined) headers.set("Content-Type", "application/json");
  if (options.auth !== false && token) headers.set("Authorization", `Bearer ${token}`);
  if (options.auth !== false && options.authToken === undefined && !path.startsWith("/auth/") && !path.startsWith("/customer") && !path.startsWith("/support") && !path.startsWith("/platform")) {
    const tenantId = tenantContextStore.getTenantId();
    if (tenantId) headers.set("X-Tenant-ID", tenantId);
  }

  let response: Response;
  try {
    response = await fetch(buildUrl(path, options.query), {
      ...options,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      headers,
    });
  } catch (cause) {
    throw new ApiError(0, "backend_unavailable", "The SupportOps API is unavailable.", cause);
  }

  const payload = await safeJson(response);
  if (!response.ok) {
    const code =
      response.status === 401
        ? "unauthorized"
        : response.status === 403
          ? "forbidden"
          : response.status === 404
            ? "not_found"
            : response.status === 409
              ? "conflict"
              : response.status === 422
                ? "validation_error"
                : "api_error";
    if (response.status === 401) {
      if (options.authToken !== undefined) {
        customerTokenStore.clear();
      } else {
        tokenStore.clear();
      }
      if (options.onUnauthorizedRedirectTo === false) {
        // Let the caller decide how to recover.
      } else if (typeof options.onUnauthorizedRedirectTo === "string") {
        redirectToPath(options.onUnauthorizedRedirectTo);
      } else {
        redirectToLogin();
      }
    }
    throw new ApiError(
      response.status,
      code,
      messageFrom(payload, `Request failed with status ${response.status}.`),
      payload,
      response.headers.get("x-request-id") ?? undefined,
    );
  }
  return payload as T;
}

export async function loginRequest<T>(email: string, password: string): Promise<T> {
  const body = new URLSearchParams({ username: email, password });
  let response: Response;
  try {
    response = await fetch(`${env.apiBaseUrl}/auth/login`, {
      method: "POST",
      body,
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
    });
  } catch (cause) {
    throw new ApiError(0, "backend_unavailable", "The SupportOps API is unavailable.", cause);
  }
  const payload = await safeJson(response);
  if (!response.ok) {
    throw new ApiError(
      response.status,
      response.status === 401 ? "invalid_credentials" : "login_failed",
      messageFrom(payload, "Sign in failed."),
      payload,
    );
  }
  return payload as T;
}

export async function submitSupportRequest(
  payload: SupportRequestCreate,
  idempotencyKey: string,
  workspaceSlug?: string | null,
): Promise<SupportRequestRead> {
  const path = workspaceSlug
    ? `/support/workspaces/${encodeURIComponent(workspaceSlug)}/requests`
    : "/support/requests";
  return apiRequest<SupportRequestRead>(path, {
    method: "POST",
    body: payload,
    auth: false,
    headers: {
      "Idempotency-Key": idempotencyKey,
    },
  });
}

export async function evaluateSupportIntake(
  payload: SupportIntakeEvaluateRequest,
  workspaceSlug?: string | null,
): Promise<SupportIntakeEvaluateRead> {
  const path = workspaceSlug
    ? `/support/workspaces/${encodeURIComponent(workspaceSlug)}/intake/evaluate`
    : "/support/intake/evaluate";
  return apiRequest<SupportIntakeEvaluateRead>(path, {
    method: "POST",
    body: payload,
    auth: false,
  });
}

export async function exchangeCustomerPortalClaim(
  token: string,
): Promise<CustomerPortalClaimExchangeResponse> {
  return apiRequest<CustomerPortalClaimExchangeResponse>(
    "/customer/portal/claims/exchange",
    {
      method: "POST",
      auth: false,
      body: { token },
    },
  );
}

export async function listCustomerTickets(): Promise<CustomerTicketListResponse> {
  return apiRequest<CustomerTicketListResponse>("/customer/tickets", {
    authToken: customerTokenStore.get(),
    onUnauthorizedRedirectTo: "/support/claim",
  });
}

export async function getCustomerTicket(
  ticketId: string,
): Promise<CustomerTicketDetail> {
  return apiRequest<CustomerTicketDetail>(`/customer/tickets/${ticketId}`, {
    authToken: customerTokenStore.get(),
    onUnauthorizedRedirectTo: "/support/claim",
  });
}

export async function uploadFile(
  file: File,
  authScope: "staff" | "customer" = "customer",
  ticketId: string,
): Promise<{
  storage_key: string;
  file_name: string;
  content_type: string;
  file_size_bytes: number;
}> {
  const token = authScope === "customer" ? customerTokenStore.get() : tokenStore.get();
  const formData = new FormData();
  formData.append("file", file);
  formData.append("ticket_id", ticketId);

  const headers = new Headers();
  headers.set("Accept", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (authScope === "staff") {
    const tenantId = tenantContextStore.getTenantId();
    if (tenantId) headers.set("X-Tenant-ID", tenantId);
  }

  const response = await fetch(`${env.apiBaseUrl}/storage/upload`, {
    method: "POST",
    body: formData,
    headers,
  });

  if (!response.ok) {
    throw new Error(`Failed to upload file (${response.status})`);
  }

  return response.json();
}

export async function getCustomerTicketMessages(
  ticketId: string,
): Promise<CustomerConversation> {
  return apiRequest<CustomerConversation>(
    `/customer/tickets/${ticketId}/messages`,
    {
      authToken: customerTokenStore.get(),
      onUnauthorizedRedirectTo: "/support/claim",
    },
  );
}

export async function postCustomerFollowUp(
  ticketId: string,
  payload: { content: string; idempotency_key: string; attachments?: unknown[] },
): Promise<CustomerFollowUpResult> {
  return apiRequest<CustomerFollowUpResult>(
    `/customer/tickets/${ticketId}/messages`,
    {
      method: "POST",
      body: payload,
      authToken: customerTokenStore.get(),
      onUnauthorizedRedirectTo: "/support/claim",
    },
  );
}

export async function postCustomerFeedback(
  ticketId: string,
  payload: { rating: number; comment?: string },
): Promise<CustomerMessage | Record<string, unknown>> {
  return apiRequest<CustomerMessage | Record<string, unknown>>(
    `/customer/tickets/${ticketId}/feedback`,
    {
      method: "POST",
      body: payload,
      authToken: customerTokenStore.get(),
      onUnauthorizedRedirectTo: "/support/claim",
    },
  );
}

export async function confirmCustomerResolution(
  ticketId: string,
  resolved: boolean,
): Promise<CustomerResolutionConfirmationResult> {
  return apiRequest<CustomerResolutionConfirmationResult>(
    `/customer/tickets/${ticketId}/resolution-confirmation`,
    {
      method: "POST",
      body: { resolved },
      authToken: customerTokenStore.get(),
      onUnauthorizedRedirectTo: "/support/claim",
    },
  );
}

export async function declineCustomerFeedback(
  ticketId: string,
): Promise<CustomerFeedbackDeclineResult> {
  return apiRequest<CustomerFeedbackDeclineResult>(
    `/customer/tickets/${ticketId}/feedback/decline`,
    {
      method: "POST",
      body: {},
      authToken: customerTokenStore.get(),
      onUnauthorizedRedirectTo: "/support/claim",
    },
  );
}

export async function updateCustomerPresence(
  ticketId: string,
  presence: "online" | "offline",
): Promise<{ ok: boolean }> {
  return apiRequest(`/customer/tickets/${ticketId}/presence`, {
    method: "POST",
    body: { presence },
    authToken: customerTokenStore.get(),
    onUnauthorizedRedirectTo: "/support/claim",
  });
}

export async function updateStaffPresence(
  ticketId: string,
  presence: "online" | "offline",
): Promise<{ ok: boolean }> {
  return apiRequest(`/staff/tickets/${ticketId}/presence`, {
    method: "POST",
    body: { presence },
  });
}

export async function updateCustomerTyping(
  ticketId: string,
  isTyping: boolean,
): Promise<{ ok: boolean }> {
  return apiRequest(`/customer/tickets/${ticketId}/typing`, {
    method: "POST",
    body: { is_typing: isTyping },
    authToken: customerTokenStore.get(),
    onUnauthorizedRedirectTo: "/support/claim",
  });
}

export async function updateStaffTyping(
  ticketId: string,
  isTyping: boolean,
): Promise<{ ok: boolean }> {
  return apiRequest(`/staff/tickets/${ticketId}/typing`, {
    method: "POST",
    body: { is_typing: isTyping },
  });
}

export async function acknowledgeCustomerMessageReceipt(
  ticketId: string,
  messageId: string,
  receipt: "delivered" | "read",
): Promise<{ message_id: string; delivered_at?: string | null; read_at?: string | null }> {
  return apiRequest(
    `/customer/tickets/${ticketId}/messages/${messageId}/${receipt}`,
    {
      method: "POST",
      body: {},
      authToken: customerTokenStore.get(),
      onUnauthorizedRedirectTo: "/support/claim",
    },
  );
}

export async function acknowledgeStaffMessageReceipt(
  ticketId: string,
  messageId: string,
  receipt: "delivered" | "read",
): Promise<{ message_id: string; delivered_at?: string | null; read_at?: string | null }> {
  return apiRequest(`/staff/tickets/${ticketId}/messages/${messageId}/${receipt}`, {
    method: "POST",
    body: {},
  });
}
export async function createResponseDraft(
  ticketId: string,
  payload: { current_text: string; source_agent_run_id?: string | null },
): Promise<TicketResponseDraft> {
  return apiRequest<TicketResponseDraft>(`/tickets/${ticketId}/response-drafts`, {
    method: "POST",
    body: payload,
  });
}

export async function updateResponseDraft(
  ticketId: string,
  draftId: string,
  payload: { current_text: string; expected_version: number },
): Promise<TicketResponseDraft> {
  return apiRequest<TicketResponseDraft>(
    `/tickets/${ticketId}/response-drafts/${draftId}`,
    {
      method: "PATCH",
      body: payload,
    },
  );
}

export async function validateResponseDraft(
  ticketId: string,
  draftId: string,
): Promise<TicketResponseValidationResult> {
  return apiRequest<TicketResponseValidationResult>(
    `/tickets/${ticketId}/response-drafts/${draftId}/validate`,
    {
      method: "POST",
      body: {},
    },
  );
}

export async function discardResponseDraft(
  ticketId: string,
  draftId: string,
): Promise<void> {
  return apiRequest(`/tickets/${ticketId}/response-drafts/${draftId}/discard`, {
    method: "POST",
  });
}

export async function sendResponseDraft(
  ticketId: string,
  draftId: string,
  payload: { expected_version: number; next_status?: string | null; attachments?: unknown[] },
): Promise<TicketResponseSendResult> {
  return apiRequest<TicketResponseSendResult>(
    `/tickets/${ticketId}/response-drafts/${draftId}/send`,
    {
      method: "POST",
      body: payload,
    },
  );
}
