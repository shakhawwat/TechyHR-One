import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SignupPage from "@/app/signup/page";
import { apiRequest } from "@/lib/api/client";
import {
  createFirebaseOwner,
  getFreshFirebaseIdToken,
  refreshFirebaseStaff,
  resendFirebaseVerification,
} from "@/lib/firebase/session";

const mocks = vi.hoisted(() => ({
  replace: vi.fn(),
  tokenSet: vi.fn(),
  tokenClear: vi.fn(),
  tenantSet: vi.fn(),
  tenantClear: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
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
  createFirebaseOwner: vi.fn(),
  refreshFirebaseStaff: vi.fn(),
  resendFirebaseVerification: vi.fn(),
  getFreshFirebaseIdToken: vi.fn(),
}));

vi.mock("@/lib/api/client", () => ({
  apiRequest: vi.fn(),
}));

async function fillSignupForm(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText(/full name/i), "Workspace Owner");
  await user.type(screen.getByLabelText(/email address/i), "owner@example.com");
  await user.type(screen.getByLabelText(/^password/i), "StrongPassword123!");
}

function configureZeroWorkspaceBootstrap() {
  vi.mocked(getFreshFirebaseIdToken).mockResolvedValue("fresh-firebase-token");
  vi.mocked(apiRequest).mockImplementation(async (path: string) => {
    if (path === "/auth/firebase/bootstrap") {
      return {
        user: {
          id: "owner-user",
          email: "owner@example.com",
          full_name: "Workspace Owner",
          role: "customer",
          is_active: true,
          created_at: "2026-08-22T00:00:00Z",
          updated_at: "2026-08-22T00:00:00Z",
        },
      } as never;
    }
    if (path === "/auth/tenant-memberships") {
      return {
        memberships: [],
        membership_count: 0,
        default_tenant_id: null,
        requires_selection: false,
        no_workspace: true,
      } as never;
    }
    throw new Error(`Unexpected API path: ${path}`);
  });
}

describe("company owner signup", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("creates a Firebase owner account without exposing a role picker", async () => {
    vi.mocked(createFirebaseOwner).mockResolvedValue({
      email: "owner@example.com",
      emailVerified: false,
    });
    const user = userEvent.setup();

    render(<SignupPage />);

    expect(screen.getByText("Welcome to SupGent")).toBeInTheDocument();
    expect(screen.queryByLabelText(/administrator/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/supervisor/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/support agent/i)).not.toBeInTheDocument();

    await fillSignupForm(user);
    await user.click(screen.getByRole("button", { name: /^create account$/i }));

    expect(createFirebaseOwner).toHaveBeenCalledWith(
      "owner@example.com",
      "StrongPassword123!",
    );
    expect(await screen.findByText("Verify your email")).toBeInTheDocument();
    expect(apiRequest).not.toHaveBeenCalled();
  });

  it("bootstraps verified Firebase owner identity and routes to company onboarding", async () => {
    configureZeroWorkspaceBootstrap();
    vi.mocked(createFirebaseOwner).mockResolvedValue({
      email: "owner@example.com",
      emailVerified: false,
    });
    vi.mocked(refreshFirebaseStaff).mockResolvedValue({
      email: "owner@example.com",
      emailVerified: true,
    });
    const user = userEvent.setup();

    render(<SignupPage />);
    await fillSignupForm(user);
    await user.click(screen.getByRole("button", { name: /^create account$/i }));
    await user.click(await screen.findByRole("button", { name: /i verified my email/i }));

    await waitFor(() =>
      expect(apiRequest).toHaveBeenCalledWith(
        "/auth/firebase/bootstrap",
        expect.objectContaining({
          method: "POST",
          authToken: "fresh-firebase-token",
          body: { full_name: "Workspace Owner" },
        }),
      ),
    );
    expect(mocks.tokenSet).toHaveBeenCalledWith("fresh-firebase-token");
    expect(mocks.tenantClear).toHaveBeenCalled();
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/onboarding/workspace"));
  });

  it("resends Firebase verification email during owner signup", async () => {
    vi.mocked(createFirebaseOwner).mockResolvedValue({
      email: "owner@example.com",
      emailVerified: false,
    });
    vi.mocked(resendFirebaseVerification).mockResolvedValue();
    const user = userEvent.setup();

    render(<SignupPage />);
    await fillSignupForm(user);
    await user.click(screen.getByRole("button", { name: /^create account$/i }));
    await user.click(await screen.findByRole("button", { name: /resend verification email/i }));

    expect(resendFirebaseVerification).toHaveBeenCalledOnce();
    expect(await screen.findByText(/Verification email sent/i)).toBeInTheDocument();
  });
});
