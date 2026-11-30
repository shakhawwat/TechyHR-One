import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { PropsWithChildren } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import StaffInvitationAcceptancePage from "@/app/invite/accept/page";
import { ApiError } from "@/lib/api/errors";
import { apiRequest } from "@/lib/api/client";
import { exchangeStaffInvitation, previewStaffInvitation } from "@/lib/api/staff-invitations";
import type { TenantRole } from "@/types/domain";
import {
  createFirebaseInvitee,
  getFreshFirebaseIdToken,
  refreshFirebaseInvitee,
  signInFirebaseInvitee,
} from "@/lib/firebase/session";

const mocks = vi.hoisted(() => ({
  invitationToken: "invite-token-abcdefghijklmnopqrstuvwxyz-123456" as string | null,
  replace: vi.fn(),
  tokenSet: vi.fn(),
  tokenClear: vi.fn(),
  tenantSet: vi.fn(),
  tenantClear: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
  useSearchParams: () => ({
    get: (key: string) => (key === "token" ? mocks.invitationToken : null),
  }),
}));

vi.mock("@/lib/api/auth", () => ({
  tokenStore: { get: vi.fn(), set: mocks.tokenSet, clear: mocks.tokenClear },
  tenantContextStore: {
    getTenantId: vi.fn(),
    setTenantId: mocks.tenantSet,
    setInMemoryTenantId: vi.fn(),
    clear: mocks.tenantClear,
  },
}));

vi.mock("@/lib/firebase/session", () => ({
  signInFirebaseInvitee: vi.fn(),
  createFirebaseInvitee: vi.fn(),
  refreshFirebaseInvitee: vi.fn(),
  resendFirebaseVerification: vi.fn(),
  getFreshFirebaseIdToken: vi.fn(),
  signOutFirebaseIfConfigured: vi.fn(),
}));

vi.mock("@/lib/api/staff-invitations", () => ({
  exchangeStaffInvitation: vi.fn(),
  previewStaffInvitation: vi.fn(),
}));

vi.mock("@/lib/api/client", () => ({
  apiRequest: vi.fn(),
}));

function wrapper() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return function Wrapper({ children }: PropsWithChildren) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  };
}

function configureSuccessfulProvisioning(
  globalRole: TenantRole = "support_agent",
  tenantRole: TenantRole = "support_agent",
) {
  vi.mocked(getFreshFirebaseIdToken).mockResolvedValue("firebase-id-token");
  vi.mocked(exchangeStaffInvitation).mockResolvedValue({
    user_id: "user-1",
    tenant_id: "tenant-1",
    membership_id: "membership-1",
    role: tenantRole,
    invitation_id: "invitation-1",
  });
  vi.mocked(apiRequest).mockImplementation(async (path: string) => {
    if (path === "/auth/me") {
      return {
        user: {
          id: "user-1",
          email: "invitee@example.com",
          full_name: "Invitee User",
          role: globalRole,
          is_active: true,
          created_at: "2026-08-19T00:00:00Z",
          updated_at: "2026-08-19T00:00:00Z",
        },
      } as never;
    }
    if (path === "/auth/tenant-memberships") {
      return {
        memberships: [{
          tenant_id: "tenant-1",
          tenant_slug: "workspace-one",
          tenant_status: "active",
          membership_id: "membership-1",
          role: tenantRole,
          permissions: ["tickets:read"],
        }],
        membership_count: 1,
        default_tenant_id: "tenant-1",
        requires_selection: false,
        no_workspace: false,
      } as never;
    }
    if (path === "/auth/tenant-context") {
      return {
        user_id: "user-1",
        tenant_id: "tenant-1",
        tenant_slug: "workspace-one",
        tenant_status: "active",
        membership_id: "membership-1",
        role: tenantRole,
        permissions: ["tickets:read"],
      } as never;
    }
    throw new Error(`Unexpected API path: ${path}`);
  });
}

async function enterCredentials(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText(/email address/i), "invitee@example.com");
  await user.type(screen.getByLabelText(/^password/i), "StrongPassword123!");
}

describe("staff invitation acceptance", () => {
  beforeEach(() => {
    mocks.invitationToken = "invite-token-abcdefghijklmnopqrstuvwxyz-123456";
    vi.clearAllMocks();
    vi.mocked(refreshFirebaseInvitee).mockResolvedValue(null);
    vi.mocked(previewStaffInvitation).mockResolvedValue({
      invited_email: "invitee@example.com",
      workspace_name: "Workspace One",
      role: "support_agent",
      expires_at: "2026-08-25T01:00:00Z",
    });
  });

  it("shows a safe error when the invitation token is missing", async () => {
    mocks.invitationToken = null;
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    expect(await screen.findByText("Invitation link is incomplete")).toBeInTheDocument();
    expect(exchangeStaffInvitation).not.toHaveBeenCalled();
  });

  it("supports an existing Firebase user sign-in path", async () => {
    configureSuccessfulProvisioning();
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({ email: "invitee@example.com", emailVerified: true });
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    expect(await screen.findByText("Workspace One")).toBeInTheDocument();
    expect(screen.getByText("Support Agent")).toBeInTheDocument();
    expect(screen.getByText("invitee@example.com")).toBeInTheDocument();
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));
    await waitFor(() => expect(signInFirebaseInvitee).toHaveBeenCalledWith("invitee@example.com", "StrongPassword123!"));
    await waitFor(() => expect(exchangeStaffInvitation).toHaveBeenCalled());
  });

  it("accepts a tenant staff membership for an existing global customer identity", async () => {
    configureSuccessfulProvisioning("customer");
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({
      email: "invitee@example.com",
      emailVerified: true,
    });
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));

    await waitFor(() =>
      expect(mocks.replace).toHaveBeenCalledWith("/dashboard/tickets"),
    );
  });

  it("supports first-time Firebase account creation and sends the user to verification state", async () => {
    vi.mocked(createFirebaseInvitee).mockResolvedValue({ email: "invitee@example.com", emailVerified: false });
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await user.click(screen.getByRole("button", { name: /create account/i }));
    await user.type(screen.getByLabelText(/full name/i), "Invitee User");
    await enterCredentials(user);
    const creationForm = screen.getByLabelText(/full name/i).closest("form");
    expect(creationForm).not.toBeNull();
    await user.click(within(creationForm!).getByRole("button", { name: /^create account$/i }));
    expect(await screen.findByText("Verify your email")).toBeInTheDocument();
    expect(screen.getByText(/Verification email sent/i)).toBeInTheDocument();
    expect(exchangeStaffInvitation).not.toHaveBeenCalled();
  });

  it("blocks invitation exchange while Firebase email is unverified", async () => {
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({ email: "invitee@example.com", emailVerified: false });
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));
    expect(await screen.findByText("Verify your email")).toBeInTheDocument();
    expect(exchangeStaffInvitation).not.toHaveBeenCalled();
  });

  it("refreshes Firebase verification state before exchanging", async () => {
    configureSuccessfulProvisioning();
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({ email: "invitee@example.com", emailVerified: false });
    vi.mocked(refreshFirebaseInvitee)
      .mockResolvedValueOnce(null)
      .mockResolvedValueOnce({ email: "invitee@example.com", emailVerified: true });
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));
    await user.click(await screen.findByRole("button", { name: /i verified my email/i }));
    await waitFor(() => expect(exchangeStaffInvitation).toHaveBeenCalled());
  });

  it("sends only the secure invitation token and Firebase bearer token to exchange", async () => {
    configureSuccessfulProvisioning();
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({ email: "invitee@example.com", emailVerified: true });
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));
    await waitFor(() => {
      expect(exchangeStaffInvitation).toHaveBeenCalledWith("firebase-id-token", {
        invitation_token: mocks.invitationToken,
        full_name: undefined,
      });
    });
  });

  it("refreshes authoritative SupportOps identity and applies the invited tenant handoff", async () => {
    configureSuccessfulProvisioning();
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({ email: "invitee@example.com", emailVerified: true });
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));
    await waitFor(() => expect(apiRequest).toHaveBeenCalledWith("/auth/me", expect.any(Object)));
    expect(apiRequest).toHaveBeenCalledWith("/auth/tenant-memberships", expect.any(Object));
    expect(apiRequest).toHaveBeenCalledWith(
      "/auth/tenant-context",
      expect.objectContaining({ headers: { "X-Tenant-ID": "tenant-1" } }),
    );
    expect(mocks.tokenSet).toHaveBeenCalledWith("firebase-id-token");
    expect(mocks.tenantSet).toHaveBeenCalledWith("tenant-1");
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/dashboard/tickets"));
  });

  it("uses the resolved tenant role for the success workspace button", async () => {
    configureSuccessfulProvisioning("administrator", "supervisor");
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({ email: "invitee@example.com", emailVerified: true });
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));

    await screen.findByText("Invitation accepted");
    await user.click(screen.getByRole("button", { name: /go to workspace/i }));

    expect(mocks.replace).toHaveBeenCalledWith("/dashboard");
  });

  it("shows wrong-email guidance without exposing the invitation token", async () => {
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({ email: "wrong@example.com", emailVerified: true });
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));
    expect(await screen.findByText(/use the invited email to continue/i)).toBeInTheDocument();
    expect(screen.getByText(/This invitation was sent to:/i)).toBeInTheDocument();
    expect(screen.getByText(/You're currently signed in as:/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /sign out and continue/i })).toBeInTheDocument();
    expect(screen.queryByText(mocks.invitationToken!)).not.toBeInTheDocument();
    expect(exchangeStaffInvitation).not.toHaveBeenCalled();
  });

  it("keeps a verified Firebase user in authenticated invitation state after exchange failure", async () => {
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({ email: "invitee@example.com", emailVerified: true });
    vi.mocked(getFreshFirebaseIdToken).mockResolvedValue("firebase-id-token");
    vi.mocked(exchangeStaffInvitation).mockRejectedValue(
      new ApiError(422, "validation_error", "This staff invitation has expired."),
    );
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));

    expect(await screen.findByText(/invitation has expired/i)).toBeInTheDocument();
    expect(await screen.findByText("Account already signed in")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /continue with this account/i })).toBeInTheDocument();
    expect(screen.queryByText("Verify your email")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /i verified my email/i })).not.toBeInTheDocument();
  });

  it("shows revoked or consumed invitations as no longer available", async () => {
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({ email: "invitee@example.com", emailVerified: true });
    vi.mocked(getFreshFirebaseIdToken).mockResolvedValue("firebase-id-token");
    vi.mocked(exchangeStaffInvitation).mockRejectedValue(
      new ApiError(422, "validation_error", "This staff invitation is no longer usable."),
    );
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));
    expect(await screen.findByText(/already been used, revoked/i)).toBeInTheDocument();
  });

  it("shows a safe network failure and does not navigate", async () => {
    vi.mocked(signInFirebaseInvitee).mockResolvedValue({ email: "invitee@example.com", emailVerified: true });
    vi.mocked(getFreshFirebaseIdToken).mockResolvedValue("firebase-id-token");
    vi.mocked(exchangeStaffInvitation).mockRejectedValue(
      new ApiError(0, "backend_unavailable", "The SupportOps API is unavailable."),
    );
    const user = userEvent.setup();
    render(<StaffInvitationAcceptancePage />, { wrapper: wrapper() });
    await enterCredentials(user);
    const beforeFailureNavigationCount = mocks.replace.mock.calls.length;
    await user.click(screen.getByRole("button", { name: /sign in and accept/i }));
    expect(await screen.findByText(/API is unavailable/i)).toBeInTheDocument();
    expect(mocks.replace).toHaveBeenCalledTimes(beforeFailureNavigationCount);
  });
});
