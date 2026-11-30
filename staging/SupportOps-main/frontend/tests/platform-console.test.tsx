import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { PropsWithChildren } from "react";
import { vi } from "vitest";
import PlatformCompanyDetailPage from "@/app/platform/companies/[tenantId]/page";
import PlatformCompaniesPage from "@/app/platform/companies/page";
import PlatformOverviewPage from "@/app/platform/page";
import { PlatformShell } from "@/components/platform/platform-shell";
import { tokenStore } from "@/lib/api/auth";
import { server } from "./test-server";

const replace = vi.fn();
let pathname = "/platform";
let tenantId = "tenant-a";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  usePathname: () => pathname,
  useParams: () => ({ tenantId }),
}));

function wrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return function Wrapper({ children }: PropsWithChildren) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  };
}

function mockPlatformAccess() {
  server.use(
    http.get("http://127.0.0.1:8000/platform/access", () =>
      HttpResponse.json({
        user_id: "platform-user",
        role: "platform_admin",
        active: true,
      }),
    ),
  );
}

function renderPlatform(children: React.ReactNode) {
  tokenStore.set("platform-token");
  mockPlatformAccess();
  return render(<PlatformShell>{children}</PlatformShell>, {
    wrapper: wrapper(),
  });
}

describe("platform control plane frontend", () => {
  beforeEach(() => {
    replace.mockReset();
    pathname = "/platform";
    tenantId = "tenant-a";
  });

  it("redirects unauthenticated users to login", async () => {
    render(<PlatformShell><div>Platform content</div></PlatformShell>, {
      wrapper: wrapper(),
    });

    await waitFor(() => {
      expect(replace).toHaveBeenCalledWith("/login?next=%2Fplatform");
    });
    expect(screen.queryByText("Platform content")).not.toBeInTheDocument();
  });

  it("sends normal tenant users without platform access to forbidden", async () => {
    tokenStore.set("tenant-admin-token");
    server.use(
      http.get("http://127.0.0.1:8000/platform/access", () =>
        HttpResponse.json({ detail: "Forbidden" }, { status: 403 }),
      ),
    );

    render(<PlatformShell><div>Platform content</div></PlatformShell>, {
      wrapper: wrapper(),
    });

    await waitFor(() => {
      expect(replace).toHaveBeenCalledWith("/forbidden");
    });
  });

  it("renders platform overview for platform administrators", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/platform/overview", () =>
        HttpResponse.json({
          tenant_count: 3,
          active_tenant_count: 2,
          inactive_tenant_count: 1,
          membership_count: 11,
          user_count: 10,
          customer_count: 7,
          support_agent_count: 4,
          ticket_count: 42,
          open_ticket_count: 9,
        }),
      ),
    );

    renderPlatform(<PlatformOverviewPage />);

    expect(await screen.findByText("SupportOps Platform Console")).toBeInTheDocument();
    expect(await screen.findByText("Open tickets")).toBeInTheDocument();
    expect(screen.getByText("9")).toBeInTheDocument();
  });

  it("renders company list and empty states", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/platform/tenants", () =>
        HttpResponse.json({
          items: [
            {
              id: "tenant-a",
              name: "Acme Support",
              slug: "acme",
              status: "active",
              created_at: "2026-08-19T00:00:00Z",
              membership_count: 5,
              administrator_count: 1,
              supervisor_count: 1,
              support_agent_count: 2,
              customer_membership_count: 1,
              customer_count: 10,
              support_queue_count: 2,
              support_agent_profile_count: 2,
              ticket_count: 12,
              open_ticket_count: 4,
            },
          ],
          page: 1,
          page_size: 50,
          total: 1,
          total_pages: 1,
        }),
      ),
    );

    renderPlatform(<PlatformCompaniesPage />);

    expect(await screen.findByText("Acme Support")).toBeInTheDocument();
    expect(screen.getByText("acme")).toBeInTheDocument();
  });

  it("renders company detail aggregate data only", async () => {
    tenantId = "tenant-a";
    server.use(
      http.get("http://127.0.0.1:8000/platform/tenants/tenant-a", () =>
        HttpResponse.json({
          id: "tenant-a",
          name: "Acme Support",
          slug: "acme",
          status: "active",
          created_at: "2026-08-19T00:00:00Z",
          membership_count: 5,
          administrator_count: 1,
          supervisor_count: 1,
          support_agent_count: 2,
          customer_membership_count: 1,
          customer_count: 10,
          support_queue_count: 2,
          support_agent_profile_count: 2,
          ticket_count: 12,
          open_ticket_count: 4,
          agent_run_count: 3,
          approval_request_count: 1,
        }),
      ),
    );

    renderPlatform(<PlatformCompanyDetailPage />);

    expect(await screen.findByText("Acme Support")).toBeInTheDocument();
    expect(screen.getByText("Agent runs")).toBeInTheDocument();
    expect(screen.queryByText(/draft_content/i)).not.toBeInTheDocument();
  });
});
