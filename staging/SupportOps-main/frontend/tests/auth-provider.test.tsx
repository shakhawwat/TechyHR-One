import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { PropsWithChildren } from "react";
import { vi } from "vitest";
import { AuthProvider, useAuth } from "@/providers/auth-provider";
import { apiRequest } from "@/lib/api/client";
import { tokenStore } from "@/lib/api/auth";
import { server } from "./test-server";

const replace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  usePathname: () => "/dashboard",
}));

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return function Wrapper({ children }: PropsWithChildren) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  };
}

function createWrapperWithClient() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  function Wrapper({ children }: PropsWithChildren) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  }
  return { queryClient, Wrapper };
}

function StaffOnlyChild() {
  useQuery({
    queryKey: ["staff-only-tickets"],
    queryFn: () => apiRequest("/tickets", { query: { page: 1, page_size: 25 } }),
  });
  return <div>Staff dashboard child rendered</div>;
}

function AuthProbe() {
  const auth = useAuth();
  return (
    <div>
      <span>Staff dashboard child rendered</span>
      <span data-testid="tenant-id">{auth.tenant?.id ?? "none"}</span>
      <span data-testid="tenant-role">{auth.role ?? "none"}</span>
      <span data-testid="global-role">{auth.user?.role ?? "none"}</span>
    </div>
  );
}

function tenantContextResponse(overrides: Partial<Record<string, string>> = {}) {
  return {
    user_id: overrides.user_id ?? "staff-user",
    tenant_id: overrides.tenant_id ?? "00000000-0000-4000-8000-000000000001",
    tenant_slug: overrides.tenant_slug ?? "supportops-legacy",
    tenant_status: "active",
    membership_id: overrides.membership_id ?? "00000000-0000-4000-8000-000000000101",
    role: overrides.role ?? "administrator",
    permissions: ["tickets:read"],
  };
}

function tenantHandoffResponse(
  contexts: Array<ReturnType<typeof tenantContextResponse>>,
) {
  return {
    memberships: contexts.map((context) => ({
      tenant_id: context.tenant_id,
      tenant_slug: context.tenant_slug,
      tenant_status: context.tenant_status,
      membership_id: context.membership_id,
      role: context.role,
      permissions: context.permissions,
    })),
    membership_count: contexts.length,
    default_tenant_id: contexts.length === 1 ? contexts[0].tenant_id : null,
    requires_selection: contexts.length > 1,
    no_workspace: contexts.length === 0,
  };
}

describe("AuthProvider dashboard gating", () => {
  beforeEach(() => {
    replace.mockReset();
    tokenStore.clear();
  });

  it("does not render dashboard children when identity has no workspace", async () => {
    tokenStore.set("customer-token");
    let ticketCalls = 0;
    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: {
            id: "customer-user",
            email: "customer@example.com",
            full_name: "Customer User",
            role: "customer",
            is_active: true,
            created_at: "2026-07-25T00:00:00Z",
            updated_at: "2026-07-25T00:00:00Z",
          },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json(
          tenantHandoffResponse([
            tenantContextResponse({
              user_id: "customer-user",
              role: "customer",
            }),
          ]),
        ),
      ),
      http.get("http://127.0.0.1:8000/tickets", () => {
        ticketCalls += 1;
        return HttpResponse.json({ detail: "Forbidden" }, { status: 403 });
      }),
    );

    render(
      <AuthProvider>
        <StaffOnlyChild />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    expect(await screen.findByText("No workspace available")).toBeInTheDocument();
    expect(screen.queryByText("Staff dashboard child rendered")).not.toBeInTheDocument();
    expect(ticketCalls).toBe(0);
  });

  it("uses a staff tenant membership even when the global compatibility role is customer", async () => {
    tokenStore.set("invited-existing-customer-token");
    const context = tenantContextResponse({
      user_id: "existing-customer-user",
      role: "support_agent",
    });
    const customerContext = tenantContextResponse({
      user_id: "existing-customer-user",
      tenant_id: "00000000-0000-4000-8000-000000000099",
      membership_id: "00000000-0000-4000-8000-000000000199",
      role: "customer",
    });
    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: {
            id: "existing-customer-user",
            email: "existing-customer@example.com",
            full_name: "Existing Customer",
            role: "customer",
            is_active: true,
            created_at: "2026-07-25T00:00:00Z",
            updated_at: "2026-07-25T00:00:00Z",
          },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json(tenantHandoffResponse([customerContext, context])),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-context", () =>
        HttpResponse.json(context),
      ),
    );

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    expect(await screen.findByTestId("tenant-role")).toHaveTextContent("support_agent");
    expect(screen.getByTestId("global-role")).toHaveTextContent("customer");
  });

  it("clears previous protected cache and routes to the new role landing on cross-tab token replacement", async () => {
    tokenStore.set("admin-token");
    const { queryClient, Wrapper } = createWrapperWithClient();
    queryClient.setQueryData(["analytics", "overview"], { previous: "admin" });

    server.use(
      http.get("http://127.0.0.1:8000/auth/me", ({ request }) => {
        const token = request.headers.get("authorization");
        const role = token === "Bearer support-token" ? "support_agent" : "administrator";
        return HttpResponse.json({
          user: {
            id: `${role}-user`,
            email: `${role}@example.com`,
            full_name: `${role} User`,
            role,
            is_active: true,
            created_at: "2026-07-25T00:00:00Z",
            updated_at: "2026-07-25T00:00:00Z",
          },
        });
      }),
      http.get("http://127.0.0.1:8000/auth/tenant-context", ({ request }) => {
        const token = request.headers.get("authorization");
        return HttpResponse.json(
          tenantContextResponse({
            role: token === "Bearer support-token" ? "support_agent" : "administrator",
            tenant_id: token === "Bearer support-token"
              ? "00000000-0000-4000-8000-000000000002"
              : "00000000-0000-4000-8000-000000000001",
            membership_id: token === "Bearer support-token"
              ? "00000000-0000-4000-8000-000000000202"
              : "00000000-0000-4000-8000-000000000101",
          }),
        );
      }),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", ({ request }) => {
        const token = request.headers.get("authorization");
        return HttpResponse.json(
          tenantHandoffResponse([
            tenantContextResponse({
              role: token === "Bearer support-token" ? "support_agent" : "administrator",
              tenant_id: token === "Bearer support-token"
                ? "00000000-0000-4000-8000-000000000002"
                : "00000000-0000-4000-8000-000000000001",
            }),
          ]),
        );
      }),
    );

    render(
      <AuthProvider>
        <div>Staff dashboard child rendered</div>
      </AuthProvider>,
      { wrapper: Wrapper },
    );

    await screen.findByText("Staff dashboard child rendered");

    act(() => {
      window.localStorage.setItem("supportops.staff.session", "support-token");
      window.dispatchEvent(
        new StorageEvent("storage", {
          key: "supportops.staff.session",
          newValue: "support-token",
          oldValue: "admin-token",
        }),
      );
    });

    await waitFor(() => {
      expect(queryClient.getQueryData(["analytics", "overview"])).toBeUndefined();
    });
    await waitFor(() => {
      expect(replace).toHaveBeenCalledWith("/dashboard/tickets");
    });
  });

  it("bootstraps tenant context and uses membership role over global user role", async () => {
    tokenStore.set("admin-global-agent-membership-token");
    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: {
            id: "staff-user",
            email: "staff@example.com",
            full_name: "Staff User",
            role: "administrator",
            is_active: true,
            created_at: "2026-07-25T00:00:00Z",
            updated_at: "2026-07-25T00:00:00Z",
          },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-context", () =>
        HttpResponse.json(
          tenantContextResponse({
            role: "support_agent",
            tenant_id: "00000000-0000-4000-8000-000000000333",
          }),
        ),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json(
          tenantHandoffResponse([
            tenantContextResponse({
              role: "support_agent",
              tenant_id: "00000000-0000-4000-8000-000000000333",
            }),
          ]),
        ),
      ),
    );

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    expect(await screen.findByText("Staff dashboard child rendered")).toBeInTheDocument();
    expect(screen.getByTestId("global-role")).toHaveTextContent("administrator");
    expect(screen.getByTestId("tenant-role")).toHaveTextContent("support_agent");
    expect(screen.getByTestId("tenant-id")).toHaveTextContent("00000000-0000-4000-8000-000000000333");
    await waitFor(() => {
      expect(replace).toHaveBeenCalledWith("/dashboard/tickets");
    });
  });

  it("clears protected tenant-scoped cache when the resolved tenant context changes", async () => {
    tokenStore.set("stable-token");
    const { queryClient, Wrapper } = createWrapperWithClient();
    let tenantRole = "administrator";
    let tenantId = "00000000-0000-4000-8000-000000000111";
    queryClient.setQueryData(["tickets", { page: 1 }], { previous: "tenant-a" });

    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: {
            id: "staff-user",
            email: "staff@example.com",
            full_name: "Staff User",
            role: "administrator",
            is_active: true,
            created_at: "2026-07-25T00:00:00Z",
            updated_at: "2026-07-25T00:00:00Z",
          },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-context", () =>
        HttpResponse.json(tenantContextResponse({ role: tenantRole, tenant_id: tenantId })),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json(
          tenantHandoffResponse([
            tenantContextResponse({ role: tenantRole, tenant_id: tenantId }),
          ]),
        ),
      ),
    );

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
      { wrapper: Wrapper },
    );

    expect(await screen.findByTestId("tenant-id")).toHaveTextContent(tenantId);

    tenantRole = "support_agent";
    tenantId = "00000000-0000-4000-8000-000000000222";
    await act(async () => {
      await queryClient.invalidateQueries({ queryKey: ["auth", "tenant-context"] });
    });

    await waitFor(() => {
      expect(queryClient.getQueryData(["tickets", { page: 1 }])).toBeUndefined();
    });
    await waitFor(() => {
      expect(screen.getByTestId("tenant-id")).toHaveTextContent(tenantId);
    });
    expect(replace).toHaveBeenCalledWith("/dashboard/tickets");
  });

  it("shows a no-workspace state when the backend reports zero active memberships", async () => {
    tokenStore.set("no-workspace-token");
    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: {
            id: "staff-user",
            email: "staff@example.com",
            full_name: "Staff User",
            role: "support_agent",
            is_active: true,
            created_at: "2026-07-25T00:00:00Z",
            updated_at: "2026-07-25T00:00:00Z",
          },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json(tenantHandoffResponse([])),
      ),
    );

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    expect(await screen.findByText("No workspace available")).toBeInTheDocument();
    expect(screen.queryByText("Staff dashboard child rendered")).not.toBeInTheDocument();
  });

  it("requires explicit tenant selection for multiple active memberships", async () => {
    tokenStore.set("multi-tenant-token");
    const tenantContextHeaders: Array<string | null> = [];
    const tenantA = tenantContextResponse({
      tenant_id: "00000000-0000-4000-8000-000000000a11",
      tenant_slug: "tenant-a",
      role: "administrator",
    });
    const tenantB = tenantContextResponse({
      tenant_id: "00000000-0000-4000-8000-000000000b22",
      tenant_slug: "tenant-b",
      role: "support_agent",
    });
    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: {
            id: "staff-user",
            email: "staff@example.com",
            full_name: "Staff User",
            role: "administrator",
            is_active: true,
            created_at: "2026-07-25T00:00:00Z",
            updated_at: "2026-07-25T00:00:00Z",
          },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json(tenantHandoffResponse([tenantA, tenantB])),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-context", ({ request }) => {
        const tenantId = request.headers.get("x-tenant-id");
        tenantContextHeaders.push(tenantId);
        return HttpResponse.json(tenantId === tenantB.tenant_id ? tenantB : tenantA);
      }),
    );

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    expect(await screen.findByText("Choose your active workspace")).toBeInTheDocument();
    expect(screen.queryByText("Staff dashboard child rendered")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /tenant-b.*support agent/i }));

    expect(await screen.findByText("Staff dashboard child rendered")).toBeInTheDocument();
    expect(screen.getByTestId("tenant-id")).toHaveTextContent(tenantB.tenant_id);
    expect(screen.getByTestId("tenant-role")).toHaveTextContent("support_agent");
    expect(tenantContextHeaders).toContain(tenantB.tenant_id);
    await waitFor(() => {
      expect(replace).toHaveBeenCalledWith("/dashboard/tickets");
    });
  });

  it("handles transient connection errors without logging out", async () => {
    tokenStore.set("transient-token");
    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({ detail: "Internal Server Error" }, { status: 500 }),
      ),
    );

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    expect(await screen.findByText("Temporary Connection Issue")).toBeInTheDocument();
    expect(replace).not.toHaveBeenCalled();
  });

  it("logs out and redirects to login on 401 unauthenticated session", async () => {
    tokenStore.set("expired-token");
    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({ detail: "Invalid token" }, { status: 401 }),
      ),
    );

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    await waitFor(() => {
      expect(replace).toHaveBeenCalledWith(expect.stringContaining("/login"));
    });
    expect(tokenStore.get()).toBeNull();
  });

  it("resolves 403 from memberships to no-workspace state without logging out", async () => {
    tokenStore.set("forbidden-workspace-token");
    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: { id: "staff-1", email: "a@a.com", full_name: "Staff", role: "administrator" },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json({ detail: "Forbidden memberships" }, { status: 403 }),
      ),
    );

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    expect(await screen.findByText("No workspace available")).toBeInTheDocument();
    expect(tokenStore.get()).toBe("forbidden-workspace-token");
    expect(replace).not.toHaveBeenCalled();
  });

  it("resolves 409 from tenant-context to workspace selection state without logging out", async () => {
    tokenStore.set("conflict-workspace-token");
    const tenantA = tenantContextResponse({
      tenant_id: "tenant-a-id",
      tenant_slug: "tenant-a",
      role: "administrator",
    });
    const tenantB = tenantContextResponse({
      tenant_id: "tenant-b-id",
      tenant_slug: "tenant-b",
      role: "support_agent",
    });

    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: { id: "staff-1", email: "a@a.com", full_name: "Staff", role: "administrator" },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json(tenantHandoffResponse([tenantA, tenantB])),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-context", () =>
        HttpResponse.json({ detail: "Conflict active tenant selection required" }, { status: 409 }),
      ),
    );

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    expect(await screen.findByText("Choose your active workspace")).toBeInTheDocument();
    expect(tokenStore.get()).toBe("conflict-workspace-token");
    expect(replace).not.toHaveBeenCalled();
  });

  it("does not destroy global session when a tenant-scoped business query returns 403", async () => {
    tokenStore.set("business-403-token");
    window.localStorage.setItem("supportops.active.tenant.id", "tenant-foo-id");

    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: { id: "staff-1", email: "a@a.com", full_name: "Staff", role: "administrator" },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json(tenantHandoffResponse([tenantContextResponse({ tenant_id: "tenant-foo-id" })])),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-context", () =>
        HttpResponse.json(tenantContextResponse({ tenant_id: "tenant-foo-id" })),
      ),
      http.get("http://127.0.0.1:8000/tickets", () =>
        HttpResponse.json({ detail: "Forbidden access to this queue" }, { status: 403 }),
      ),
    );

    function TestBusinessChild() {
      const { isError, error } = useQuery({
        queryKey: ["staff-tickets"],
        queryFn: () => apiRequest("/tickets"),
        retry: false,
      });
      return (
        <div>
          <span>Test business child rendered</span>
          {isError && <span data-testid="error-status">{(error as { status?: number }).status}</span>}
        </div>
      );
    }

    render(
      <AuthProvider>
        <TestBusinessChild />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    expect(await screen.findByText("Test business child rendered")).toBeInTheDocument();
    expect(await screen.findByTestId("error-status")).toHaveTextContent("403");
    expect(tokenStore.get()).toBe("business-403-token");
    expect(replace).not.toHaveBeenCalled();
  });

  it("suppresses staff X-Tenant-ID headers for auth, customer, and support routes", async () => {
    let capturedAuthHeader: string | null = null;
    let capturedCustomerHeader: string | null = null;
    let capturedTicketsHeader: string | null = null;

    tokenStore.set("staff-token");
    window.localStorage.setItem("supportops.active.tenant.id", "tenant-foo-id");

    server.use(
      http.get("http://127.0.0.1:8000/auth/me", ({ request }) => {
        capturedAuthHeader = request.headers.get("x-tenant-id");
        return HttpResponse.json({
          user: { id: "staff-1", email: "a@a.com", full_name: "Staff", role: "administrator" },
        });
      }),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json(tenantHandoffResponse([tenantContextResponse({ tenant_id: "tenant-foo-id" })])),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-context", () =>
        HttpResponse.json(tenantContextResponse({ tenant_id: "tenant-foo-id" })),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets", ({ request }) => {
        capturedCustomerHeader = request.headers.get("x-tenant-id");
        return HttpResponse.json({ items: [] });
      }),
      http.get("http://127.0.0.1:8000/tickets", ({ request }) => {
        capturedTicketsHeader = request.headers.get("x-tenant-id");
        return HttpResponse.json({ items: [] });
      }),
    );

    function TestChild() {
      useQuery({
        queryKey: ["customer-tickets"],
        queryFn: () => apiRequest("/customer/tickets", { authToken: "customer-token" }),
      });
      useQuery({
        queryKey: ["staff-tickets"],
        queryFn: () => apiRequest("/tickets"),
      });
      return <div>Test child rendered</div>;
    }

    render(
      <AuthProvider>
        <TestChild />
      </AuthProvider>,
      { wrapper: createWrapper() },
    );

    await screen.findByText("Test child rendered");
    expect(capturedAuthHeader).toBeNull();
    expect(capturedCustomerHeader).toBeNull();
    expect(capturedTicketsHeader).toBe("tenant-foo-id");
  });
});
