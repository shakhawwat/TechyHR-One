import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import type { PropsWithChildren } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import EmployeesPage from "@/app/dashboard/employees/page";
import { server } from "./test-server";

const authMocks = vi.hoisted(() => ({
  role: "administrator" as "administrator" | "supervisor" | "support_agent",
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({
    user: {
      id: "admin-user",
      email: "admin@example.com",
      full_name: "Admin User",
      role: "customer",
    },
    role: authMocks.role,
  }),
}));

function wrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return function Wrapper({ children }: PropsWithChildren) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  };
}

const employee = {
  id: "membership-1",
  created_at: "2026-08-22T01:00:00Z",
  updated_at: "2026-08-22T01:00:00Z",
  membership_id: "membership-1",
  tenant_id: "tenant-1",
  user_id: "agent-user",
  email: "ada@example.com",
  full_name: "Ada Agent",
  role: "support_agent",
  is_active: true,
  support_agent_profile: {
    id: "profile-1",
    created_at: "2026-08-22T01:00:00Z",
    updated_at: "2026-08-22T01:00:00Z",
    user_id: "agent-user",
    user_full_name: "Ada Agent",
    user_role: "support_agent",
    user_is_active: true,
    availability_status: "available",
    is_assignable: true,
    max_active_assignments: 6,
    current_shift_started_at: null,
    active_workload: 2,
    queue_memberships: [{
      id: "queue-membership-1",
      created_at: "2026-08-22T01:00:00Z",
      updated_at: "2026-08-22T01:00:00Z",
      agent_profile_id: "profile-1",
      queue_id: "queue-1",
      queue_name: "billing_support",
      skill_level: "standard",
      responsibility_type: "primary",
      is_active: true,
    }],
  },
};

function installBaseHandlers(extraHandlers: Parameters<typeof server.use>) {
  server.use(
    ...extraHandlers,
    http.get("http://127.0.0.1:8000/employees", () =>
      HttpResponse.json({
        employees: [employee],
        page: 1,
        page_size: 50,
        total: 1,
        total_pages: 1,
        generated_at: "2026-08-22T01:00:00Z",
      }),
    ),
    http.get("http://127.0.0.1:8000/staff/invitations", () =>
      HttpResponse.json([
        {
          id: "invitation-1",
          created_at: "2026-08-22T01:00:00Z",
          updated_at: "2026-08-22T01:00:00Z",
          tenant_id: "tenant-1",
          invited_email: "pending@example.com",
          intended_role: "support_agent",
          invited_by_user_id: "admin-user",
          status: "pending",
          expires_at: "2026-08-25T01:00:00Z",
          accepted_at: null,
          revoked_at: null,
          accepted_by_user_id: null,
          delivery_status: "copy_link",
          delivery_error: null,
          delivery_attempted_at: "2026-08-22T01:00:00Z",
          reissued_at: null,
        },
        {
          id: "invitation-accepted",
          created_at: "2026-08-22T01:00:00Z",
          updated_at: "2026-08-22T01:00:00Z",
          tenant_id: "tenant-1",
          invited_email: "accepted@example.com",
          intended_role: "supervisor",
          invited_by_user_id: "admin-user",
          status: "accepted",
          expires_at: "2026-08-25T01:00:00Z",
          accepted_at: "2026-08-22T03:00:00Z",
          revoked_at: null,
          accepted_by_user_id: "accepted-user",
          delivery_status: "sent",
          delivery_error: null,
          delivery_attempted_at: "2026-08-22T02:00:00Z",
          reissued_at: null,
        },
        {
          id: "invitation-revoked",
          created_at: "2026-08-22T01:00:00Z",
          updated_at: "2026-08-22T01:00:00Z",
          tenant_id: "tenant-1",
          invited_email: "revoked@example.com",
          intended_role: "administrator",
          invited_by_user_id: "admin-user",
          status: "revoked",
          expires_at: "2026-08-25T01:00:00Z",
          accepted_at: null,
          revoked_at: "2026-08-22T03:00:00Z",
          accepted_by_user_id: null,
          delivery_status: "failed",
          delivery_error: "Email provider is unreachable.",
          delivery_attempted_at: "2026-08-22T02:00:00Z",
          reissued_at: null,
        },
      ]),
    ),
    http.get("http://127.0.0.1:8000/assignments/queues", () =>
      HttpResponse.json([{
        id: "queue-1",
        created_at: "2026-08-22T01:00:00Z",
        updated_at: "2026-08-22T01:00:00Z",
        name: "billing_support",
        display_name: "Billing Support",
        description: null,
        is_active: true,
        requires_supervisor: false,
        max_active_assignments_per_agent: 8,
      }]),
    ),
  );
}

describe("EmployeesPage staff lifecycle", () => {
  beforeEach(() => {
    authMocks.role = "administrator";
  });

  it("renders the employee table before secondary invitation and queue metadata finish", async () => {
    let invitationCalls = 0;
    let queueCalls = 0;
    installBaseHandlers([
      http.get("http://127.0.0.1:8000/staff/invitations", () => {
        invitationCalls += 1;
        return HttpResponse.json({ detail: "slow secondary dependency" }, { status: 503 });
      }),
      http.get("http://127.0.0.1:8000/assignments/queues", async () => {
        queueCalls += 1;
        await delay(100);
        return HttpResponse.json([]);
      }),
    ]);

    render(<EmployeesPage />, { wrapper: wrapper() });

    expect(await screen.findByText("Ada Agent")).toBeInTheDocument();
    expect(screen.getByText("Showing 1 of 1 employees")).toBeInTheDocument();
    expect(invitationCalls).toBe(1);
    await waitFor(() => expect(queueCalls).toBe(1));
    expect(await screen.findByText(/Invitation history is temporarily unavailable/i)).toBeInTheDocument();
  });

  it("sends backend pagination and search parameters for the employee directory", async () => {
    const requestedUrls: string[] = [];
    installBaseHandlers([
      http.get("http://127.0.0.1:8000/employees", ({ request }) => {
        requestedUrls.push(request.url);
        return HttpResponse.json({
          employees: [employee],
          page: Number(new URL(request.url).searchParams.get("page") ?? "1"),
          page_size: 50,
          total: 75,
          total_pages: 2,
          generated_at: "2026-08-22T01:00:00Z",
        });
      }),
    ]);

    const user = userEvent.setup();
    render(<EmployeesPage />, { wrapper: wrapper() });

    expect(await screen.findByText("Showing 1 of 75 employees")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /next/i }));
    await waitFor(() => expect(requestedUrls.some((url) => url.includes("page=2"))).toBe(true));
    await user.type(screen.getByPlaceholderText(/search employees/i), "Ada");
    await waitFor(() => expect(requestedUrls.some((url) => url.includes("search=Ada"))).toBe(true));
  });

  it("creates a support-agent invitation and shows truthful copy-link delivery", async () => {
    let invitePayload: unknown = null;
    installBaseHandlers([
      http.post("http://127.0.0.1:8000/staff/invitations", async ({ request }) => {
        invitePayload = await request.json();
        return HttpResponse.json({
          invitation: {
            id: "invitation-new",
            created_at: "2026-08-22T02:00:00Z",
            updated_at: "2026-08-22T02:00:00Z",
            tenant_id: "tenant-1",
            invited_email: "new-agent@example.com",
            intended_role: "support_agent",
            invited_by_user_id: "admin-user",
            status: "pending",
            expires_at: "2026-08-25T02:00:00Z",
            accepted_at: null,
            revoked_at: null,
            accepted_by_user_id: null,
            delivery_status: "copy_link",
            delivery_error: null,
            delivery_attempted_at: "2026-08-22T02:00:00Z",
            reissued_at: null,
          },
          invitation_token: "raw-token",
          invitation_url: "http://localhost:3000/invite/accept?token=raw-token",
          delivery_status: "copy_link",
          delivery_error: null,
        }, { status: 201 });
      }),
    ]);

    const user = userEvent.setup();
    render(<EmployeesPage />, { wrapper: wrapper() });

    await user.click(await screen.findByRole("button", { name: /\+ invite employee/i }));
    await user.type(screen.getByLabelText(/email/i), "new-agent@example.com");
    await user.selectOptions(screen.getByLabelText(/^queue$/i), "queue-1");
    await user.clear(screen.getByLabelText(/capacity/i));
    await user.type(screen.getByLabelText(/capacity/i), "4");
    await user.click(screen.getByRole("button", { name: /create invitation/i }));

    await screen.findByText("Invitation created.");
    expect(screen.getAllByText("Manual link").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /copy invitation link/i })).toBeInTheDocument();
    expect(screen.queryByText("copy_link")).not.toBeInTheDocument();
    expect(invitePayload).toMatchObject({
      email: "new-agent@example.com",
      role: "support_agent",
      support_agent: {
        max_active_assignments: 4,
        queue_memberships: [{
          queue_id: "queue-1",
          skill_level: "standard",
          responsibility_type: "primary",
          is_active: true,
        }],
      },
    });
  });

  it("renders friendly invitation states and state-aware actions", async () => {
    installBaseHandlers([]);
    const user = userEvent.setup();
    render(<EmployeesPage />, { wrapper: wrapper() });

    expect(await screen.findByText("Manual link")).toBeInTheDocument();
    expect(screen.getByText("Email sent")).toBeInTheDocument();
    expect(screen.getByText("Delivery failed")).toBeInTheDocument();
    expect(screen.queryByText("copy_link")).not.toBeInTheDocument();

    const acceptedRow = screen.getByText("accepted@example.com").closest("tr");
    expect(acceptedRow).not.toBeNull();
    expect(within(acceptedRow!).getByRole("button", { name: /view employee/i })).toBeInTheDocument();
    expect(within(acceptedRow!).queryByRole("button", { name: /revoke/i })).not.toBeInTheDocument();

    const revokedRow = screen.getByText("revoked@example.com").closest("tr");
    expect(revokedRow).not.toBeNull();
    await user.click(within(revokedRow!).getByRole("button", { name: /reinvite/i }));
    expect(await screen.findByDisplayValue("revoked@example.com")).toBeInTheDocument();
  });

  it("shows copy-new-link after resend and explains old link invalidation", async () => {
    installBaseHandlers([
      http.post("http://127.0.0.1:8000/staff/invitations/invitation-1/resend", () =>
        HttpResponse.json({
          invitation: {
            id: "invitation-1",
            created_at: "2026-08-22T01:00:00Z",
            updated_at: "2026-08-22T04:00:00Z",
            tenant_id: "tenant-1",
            invited_email: "pending@example.com",
            intended_role: "support_agent",
            invited_by_user_id: "admin-user",
            status: "pending",
            expires_at: "2026-08-25T04:00:00Z",
            accepted_at: null,
            revoked_at: null,
            accepted_by_user_id: null,
            delivery_status: "copy_link",
            delivery_error: null,
            delivery_attempted_at: "2026-08-22T04:00:00Z",
            reissued_at: "2026-08-22T04:00:00Z",
          },
          invitation_token: "new-token",
          invitation_url: "http://localhost:3000/invite/accept?token=new-token",
          delivery_status: "copy_link",
          delivery_error: null,
        }),
      ),
    ]);

    const user = userEvent.setup();
    render(<EmployeesPage />, { wrapper: wrapper() });
    const pendingRow = await screen.findByText("pending@example.com");
    await user.click(within(pendingRow.closest("tr")!).getByRole("button", { name: /resend/i }));

    expect(await screen.findByText("Invitation renewed.")).toBeInTheDocument();
    expect(screen.getByText(/previous link can no longer be used/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /copy new invitation link/i })).toBeInTheDocument();
  });

  it("limits supervisor invitation controls to support-agent invitations", async () => {
    authMocks.role = "supervisor";
    installBaseHandlers([
      http.post("http://127.0.0.1:8000/staff/invitations", async ({ request }) => {
        const payload = await request.json() as { email: string; role: string };
        return HttpResponse.json({
          invitation: {
            id: "supervisor-created-invitation",
            created_at: "2026-08-22T02:00:00Z",
            updated_at: "2026-08-22T02:00:00Z",
            tenant_id: "tenant-1",
            invited_email: payload.email,
            intended_role: payload.role,
            invited_by_user_id: "supervisor-user",
            status: "pending",
            expires_at: "2026-08-25T02:00:00Z",
            accepted_at: null,
            revoked_at: null,
            accepted_by_user_id: null,
            delivery_status: "copy_link",
            delivery_error: null,
            delivery_attempted_at: "2026-08-22T02:00:00Z",
            reissued_at: null,
          },
          invitation_token: "raw-token",
          invitation_url: "http://localhost:3000/invite/accept?token=raw-token",
          delivery_status: "copy_link",
          delivery_error: null,
        }, { status: 201 });
      }),
    ]);

    const user = userEvent.setup();
    render(<EmployeesPage />, { wrapper: wrapper() });

    await user.click(await screen.findByRole("button", { name: /\+ invite employee/i }));
    const roleSelect = screen.getByLabelText(/^role$/i);
    expect(within(roleSelect).getByRole("option", { name: /support agent/i })).toBeInTheDocument();
    expect(within(roleSelect).queryByRole("option", { name: /^supervisor$/i })).not.toBeInTheDocument();
    expect(within(roleSelect).queryByRole("option", { name: /^administrator$/i })).not.toBeInTheDocument();
    expect(screen.getByText("Advanced setup")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/email/i), "supervisor-agent@example.com");
    await user.click(screen.getByRole("button", { name: /create invitation/i }));
    expect(await screen.findByText("Invitation created.")).toBeInTheDocument();

    const supportAgentRow = screen.getByText("pending@example.com").closest("tr");
    expect(supportAgentRow).not.toBeNull();
    expect(within(supportAgentRow!).getByRole("button", { name: /resend/i })).toBeEnabled();
    expect(within(supportAgentRow!).getByRole("button", { name: /revoke/i })).toBeEnabled();

    const higherRoleRow = screen.getByText("revoked@example.com").closest("tr");
    expect(higherRoleRow).not.toBeNull();
    expect(within(higherRoleRow!).getByRole("button", { name: /reinvite/i })).toBeDisabled();
  });

  it("does not show invitation controls to support agents", async () => {
    authMocks.role = "support_agent";
    installBaseHandlers([]);

    render(<EmployeesPage />, { wrapper: wrapper() });

    expect(await screen.findByText("Forbidden")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /\+ invite employee/i })).not.toBeInTheDocument();
    expect(screen.queryByText("Invitation status")).not.toBeInTheDocument();
  });

  it("manages tenant-local membership activation without global user deletion", async () => {
    let employeePatch: unknown = null;
    installBaseHandlers([
      http.patch("http://127.0.0.1:8000/employees/membership-1", async ({ request }) => {
        employeePatch = await request.json();
        return HttpResponse.json({ ...employee, is_active: false });
      }),
      http.patch("http://127.0.0.1:8000/assignments/agents/profile-1", () =>
        HttpResponse.json(employee.support_agent_profile),
      ),
    ]);

    const user = userEvent.setup();
    render(<EmployeesPage />, { wrapper: wrapper() });

    const row = await screen.findByText("Ada Agent");
    await user.click(within(row.closest("tr")!).getByRole("button", { name: /manage/i }));
    await user.click(screen.getByLabelText(/active in this tenant/i));
    await user.click(screen.getByRole("button", { name: /save changes/i }));

    await waitFor(() => expect(employeePatch).toMatchObject({
      role: "support_agent",
      is_active: false,
    }));
  });
});
