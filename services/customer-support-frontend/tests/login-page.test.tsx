import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import LoginPage from "@/app/login/page";
import { apiRequest } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import {
  getFreshFirebaseIdToken,
  refreshFirebaseStaff,
  resendFirebaseVerification,
  signInFirebaseStaff,
} from "@/lib/firebase/session";

const mocks = vi.hoisted(() => ({
  replace: vi.fn(),
  tokenSet: vi.fn(),
  tokenClear: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
}));

vi.mock("@/lib/api/auth", () => ({
  tokenStore: { get: vi.fn(), set: mocks.tokenSet, clear: mocks.tokenClear },
}));

vi.mock("@/lib/firebase/session", () => ({
  signInFirebaseStaff: vi.fn(),
  refreshFirebaseStaff: vi.fn(),
  resendFirebaseVerification: vi.fn(),
  getFreshFirebaseIdToken: vi.fn(),
}));

vi.mock("@/lib/api/client", () => ({
  apiRequest: vi.fn(),
}));

function handoffResponse(
  roles: string[],
  {
    requiresSelection = roles.length > 1,
    noWorkspace = roles.length === 0,
  }: { requiresSelection?: boolean; noWorkspace?: boolean } = {},
) {
  return {
    memberships: roles.map((role, index) => ({
      tenant_id: `tenant-${index + 1}`,
      tenant_slug: `workspace-${index + 1}`,
      tenant_status: "active",
      membership_id: `membership-${index + 1}`,
      role,
      permissions: ["tickets:read"],
    })),
    membership_count: roles.length,
    default_tenant_id: roles.length === 1 ? "tenant-1" : null,
    requires_selection: requiresSelection,
    no_workspace: noWorkspace,
  };
}

function configureSuccessfulSupportOpsLogin(roles = ["administrator"]) {
  vi.mocked(getFreshFirebaseIdToken).mockResolvedValue("fresh-firebase-token");
  vi.mocked(apiRequest).mockImplementation(async (path: string) => {
    if (path === "/auth/tenant-memberships") {
      return handoffResponse(roles) as never;
    }
    throw new Error(`Unexpected API path: ${path}`);
  });
}

async function enterCredentials(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText(/email address/i), "staff@example.com");
  await user.type(screen.getByLabelText(/^password/i), "StrongPassword123!");
}

describe("staff login", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState({}, "", "/login");
  });

  it("leaves login after a verified Firebase sign-in and staff handoff", async () => {
    configureSuccessfulSupportOpsLogin();
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: true });
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    await waitFor(() => expect(apiRequest).toHaveBeenCalledWith("/auth/tenant-memberships"));
    expect(apiRequest).not.toHaveBeenCalledWith("/auth/tenant-context", expect.anything());
    expect(apiRequest).not.toHaveBeenCalledWith("/auth/me");
    expect(mocks.tokenSet).toHaveBeenCalledWith("fresh-firebase-token");
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/dashboard"));
  });

  it.each([
    ["administrator"],
    ["supervisor"],
    ["support_agent"],
  ])("hands one %s workspace to the authenticated app bootstrap", async (role) => {
    configureSuccessfulSupportOpsLogin([role]);
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: true });
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    await waitFor(() => expect(apiRequest).toHaveBeenCalledWith("/auth/tenant-memberships"));
    expect(apiRequest).not.toHaveBeenCalledWith("/auth/tenant-context", expect.anything());
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/dashboard"));
  });

  it("does not authorize an arbitrary first workspace when multiple workspaces exist", async () => {
    configureSuccessfulSupportOpsLogin(["administrator", "support_agent"]);
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: true });
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    await waitFor(() => expect(apiRequest).toHaveBeenCalledWith("/auth/tenant-memberships"));
    expect(apiRequest).not.toHaveBeenCalledWith("/auth/tenant-context", expect.anything());
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/dashboard"));
  });

  it("hands zero-workspace accounts to the authenticated no-workspace flow", async () => {
    configureSuccessfulSupportOpsLogin([]);
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: true });
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    await waitFor(() => expect(apiRequest).toHaveBeenCalledWith("/auth/tenant-memberships"));
    expect(apiRequest).not.toHaveBeenCalledWith("/auth/tenant-context", expect.anything());
    expect(mocks.replace).not.toHaveBeenCalledWith("/forbidden");
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/dashboard"));
  });

  it("preserves a safe dashboard next destination for AuthProvider to validate", async () => {
    window.history.replaceState({}, "", "/login?next=%2Fdashboard%2Ftickets%3Fstatus%3Dopen");
    configureSuccessfulSupportOpsLogin(["support_agent"]);
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: true });
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    await waitFor(() => {
      expect(mocks.replace).toHaveBeenCalledWith("/dashboard/tickets?status=open");
    });
  });

  it("drops unsafe next destinations and enters the authenticated app", async () => {
    window.history.replaceState({}, "", "/login?next=https%3A%2F%2Fevil.example");
    configureSuccessfulSupportOpsLogin(["administrator"]);
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: true });
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/dashboard"));
  });

  it("shows verification-required state and does not call SupportOps for an unverified user", async () => {
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: false });
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    expect(await screen.findByText("Verify your email")).toBeInTheDocument();
    expect(apiRequest).not.toHaveBeenCalled();
    expect(getFreshFirebaseIdToken).not.toHaveBeenCalled();
    expect(mocks.tokenSet).not.toHaveBeenCalled();
  });

  it("resends the Firebase verification email", async () => {
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: false });
    vi.mocked(resendFirebaseVerification).mockResolvedValue();
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));
    await user.click(await screen.findByRole("button", { name: /resend verification email/i }));

    expect(resendFirebaseVerification).toHaveBeenCalledOnce();
    expect(await screen.findByText(/Verification email sent/i)).toBeInTheDocument();
  });

  it("reloads verification and uses a fresh token before retrying SupportOps", async () => {
    configureSuccessfulSupportOpsLogin();
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: false });
    vi.mocked(refreshFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: true });
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));
    await user.click(await screen.findByRole("button", { name: /i verified my email/i }));

    await waitFor(() => expect(refreshFirebaseStaff).toHaveBeenCalledOnce());
    expect(getFreshFirebaseIdToken).toHaveBeenCalledOnce();
    await waitFor(() => expect(apiRequest).toHaveBeenCalledWith("/auth/tenant-memberships"));
    expect(apiRequest).not.toHaveBeenCalledWith("/auth/me");
    expect(apiRequest).not.toHaveBeenCalledWith("/auth/tenant-context", expect.anything());
  });

  it("keeps a safe authorization failure visible after email verification", async () => {
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: false });
    vi.mocked(refreshFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: true });
    vi.mocked(getFreshFirebaseIdToken).mockResolvedValue("fresh-firebase-token");
    vi.mocked(apiRequest).mockRejectedValue(
      new ApiError(401, "unauthorized", "Authentication token is invalid."),
    );
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));
    await user.click(await screen.findByRole("button", { name: /i verified my email/i }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      "We couldn't sign you in to this SupGent workspace.",
    );
    expect(getFreshFirebaseIdToken).toHaveBeenCalledOnce();
    expect(apiRequest).toHaveBeenCalledWith("/auth/tenant-memberships");
    expect(mocks.tokenClear).toHaveBeenCalled();
    expect(mocks.replace).not.toHaveBeenCalled();
  });

  it("shows a safe generic access failure when verified Firebase auth is denied", async () => {
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: true });
    vi.mocked(getFreshFirebaseIdToken).mockResolvedValue("fresh-firebase-token");
    vi.mocked(apiRequest).mockRejectedValue(
      new ApiError(401, "unauthorized", "Authentication token is invalid."),
    );
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "We couldn't sign you in to this SupGent workspace.",
    );
    expect(screen.queryByText("fresh-firebase-token")).not.toBeInTheDocument();
    expect(mocks.tokenClear).toHaveBeenCalled();
  });

  it("shows a visible error if post-auth navigation fails", async () => {
    configureSuccessfulSupportOpsLogin(["administrator"]);
    mocks.replace.mockImplementationOnce(() => {
      throw new Error("Navigation failed.");
    });
    vi.mocked(signInFirebaseStaff).mockResolvedValue({ email: "staff@example.com", emailVerified: true });
    const user = userEvent.setup();

    render(<LoginPage />);
    await enterCredentials(user);
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Navigation failed.");
    expect(mocks.tokenClear).toHaveBeenCalled();
  });
});
