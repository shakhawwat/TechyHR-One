import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";
import { AppShell } from "@/components/shell/app-shell";
import { RoleAwareSidebar } from "@/components/layout/role-aware-sidebar";
import type { TenantMembershipOption } from "@/types/domain";

let currentPathname = "/dashboard/tickets";
let currentSearch = "";
let currentRole: "support_agent" | "supervisor" | "administrator" = "support_agent";
let currentTenantRole: "support_agent" | "supervisor" | "administrator" | null = null;
let currentTenantId = "tenant-one";
let currentTenantOptions: TenantMembershipOption[] = [
  {
    tenant_id: "tenant-one",
    tenant_slug: "acme-support",
    tenant_status: "active",
    membership_id: "membership-one",
    role: "support_agent",
    permissions: ["tickets:read"],
  },
];
const selectTenant = vi.fn();
const logout = vi.fn();
const setTheme = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => currentPathname,
  useSearchParams: () => new URLSearchParams(currentSearch),
}));

vi.mock("next-themes", () => ({
  useTheme: () => ({
    resolvedTheme: "light",
    setTheme,
  }),
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({
    user: {
      id: "user-role-nav",
      full_name: "Role Navigation",
      role: currentRole,
    },
    tenant: {
      id: currentTenantId,
      slug: currentTenantOptions.find((option) => option.tenant_id === currentTenantId)?.tenant_slug ?? "acme-support",
      status: "active",
    },
    role: currentTenantRole ?? currentRole,
    tenantOptions: currentTenantOptions,
    selectTenant,
    logout,
  }),
}));

describe("role-aware navigation", () => {
  beforeEach(() => {
    currentPathname = "/dashboard/tickets";
    currentSearch = "";
    currentRole = "support_agent";
    currentTenantRole = null;
    currentTenantId = "tenant-one";
    currentTenantOptions = [
      {
        tenant_id: "tenant-one",
        tenant_slug: "acme-support",
        tenant_status: "active",
        membership_id: "membership-one",
        role: "support_agent",
        permissions: ["tickets:read"],
      },
    ];
    selectTenant.mockClear();
    logout.mockClear();
    setTheme.mockClear();
  });

  it("does not expose restricted administration/supervisor links to a support-agent", () => {
    render(<RoleAwareSidebar />);

    expect(screen.queryByText("Conversation Context")).not.toBeInTheDocument();
    expect(screen.queryByText("Restricted")).not.toBeInTheDocument();
    expect(screen.queryByText("Platform Console")).not.toBeInTheDocument();
  });

  it("marks filtered ticket navigation active using the query string", () => {
    currentSearch = "status=waiting_for_customer";
    render(<RoleAwareSidebar />);

    const waiting = screen.getByRole("link", { name: /awaiting customer/i });
    const inbox = screen.getByRole("link", { name: /^inbox$/i });
    expect(waiting).toHaveAttribute("aria-current", "page");
    expect(inbox).not.toHaveAttribute("aria-current");
  });

  it("keeps support-agent ticket filters under the ticket inbox route", () => {
    render(<RoleAwareSidebar />);

    expect(screen.getByRole("link", { name: /^inbox$/i })).toHaveAttribute(
      "href",
      "/dashboard/tickets",
    );
    expect(screen.getByRole("link", { name: /live conversations/i })).toHaveAttribute(
      "href",
      "/dashboard/tickets?status=in_progress",
    );
    expect(screen.getByRole("link", { name: /awaiting customer/i })).toHaveAttribute(
      "href",
      "/dashboard/tickets?status=waiting_for_customer",
    );
    expect(screen.getByRole("link", { name: /awaiting approval/i })).toHaveAttribute(
      "href",
      "/dashboard/tickets?status=waiting_for_approval",
    );
    expect(screen.getByRole("link", { name: /resolved/i })).toHaveAttribute(
      "href",
      "/dashboard/tickets?status=resolved",
    );
  });

  it("shows complete supervisor operations navigation", () => {
    currentRole = "supervisor";
    render(<RoleAwareSidebar />);

    expect(screen.getByRole("link", { name: /command center/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /team inbox/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /approvals/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /queues \/ routing/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^workforce$/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /service levels/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /ai quality/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /ai controls/i })).not.toBeInTheDocument();
  });

  it("shows administrator operating-system navigation", () => {
    currentRole = "administrator";
    render(<RoleAwareSidebar />);

    expect(screen.getByRole("link", { name: /command center/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^inbox$/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^approvals$/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /knowledge/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /ai operations/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /ai quality/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /team \/ workforce/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /queues \/ routing/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /ai controls/i })).toBeInTheDocument();
  });

  it("uses tenant membership role for navigation when it differs from global user role", () => {
    currentRole = "administrator";
    currentTenantRole = "support_agent";
    render(<RoleAwareSidebar />);

    expect(screen.getByRole("link", { name: /^inbox$/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /command center/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /ai quality/i })).not.toBeInTheDocument();
  });

  it("keeps the support-agent workspace focused on direct customer work", () => {
    currentRole = "support_agent";
    render(<RoleAwareSidebar />);

    expect(screen.getByRole("link", { name: /^inbox$/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /live conversations/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /awaiting customer/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /awaiting approval/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /resolved/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /ai operations/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /ai controls/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^workforce$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^approvals$/i })).not.toBeInTheDocument();
  });

  it("shows the active single workspace without an unnecessary selector", () => {
    currentTenantOptions = [
      {
        tenant_id: "tenant-one",
        tenant_slug: "acme-support",
        tenant_status: "active",
        membership_id: "membership-one",
        role: "administrator",
        permissions: ["employees:read"],
      },
    ];
    currentTenantRole = "administrator";

    render(<RoleAwareSidebar />);

    expect(screen.getByText("Workspace")).toBeInTheDocument();
    expect(screen.getAllByText("acme-support").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Workspace Admin").length).toBeGreaterThan(0);
    expect(screen.queryByRole("combobox", { name: /active workspace/i })).not.toBeInTheDocument();
  });

  it("lets multi-workspace staff choose only tenant membership options", () => {
    currentTenantId = "tenant-two";
    currentTenantRole = "supervisor";
    currentTenantOptions = [
      {
        tenant_id: "tenant-one",
        tenant_slug: "acme-support",
        tenant_status: "active",
        membership_id: "membership-one",
        role: "administrator",
        permissions: ["employees:read"],
      },
      {
        tenant_id: "tenant-two",
        tenant_slug: "beta-support",
        tenant_status: "active",
        membership_id: "membership-two",
        role: "supervisor",
        permissions: ["tickets:read"],
      },
    ];

    render(<RoleAwareSidebar />);

    const selector = screen.getByRole("combobox", { name: /active workspace/i });
    expect(selector).toHaveValue("tenant-two");
    expect(screen.getByRole("option", { name: "acme-support · Workspace Admin" })).toHaveValue("tenant-one");
    expect(screen.getByRole("option", { name: "beta-support · Support Lead" })).toHaveValue("tenant-two");

    fireEvent.change(selector, { target: { value: "tenant-one" } });

    expect(selectTenant).toHaveBeenCalledWith("tenant-one");
  });

  it("renders the canonical Logo.svg in the sidebar brand", () => {
    render(<RoleAwareSidebar />);

    expect(screen.getAllByAltText("SupGent")[0]).toHaveAttribute("src", "/Logo.svg");
  });

  it("preserves sidebar user utilities", () => {
    render(<RoleAwareSidebar />);

    expect(screen.getByRole("button", { name: /switch to dark theme/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /notifications/i })).toBeInTheDocument();
    expect(screen.getByText("Role Navigation")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /switch to dark theme/i }));
    expect(setTheme).toHaveBeenCalledWith("dark");
    fireEvent.click(screen.getByRole("button", { name: /sign out/i }));
    expect(logout).toHaveBeenCalledTimes(1);
  });

  it("uses the sidebar shell instead of a duplicated top primary navigation", () => {
    currentRole = "administrator";
    currentPathname = "/dashboard";
    render(<AppShell><div>Dashboard content</div></AppShell>);

    expect(screen.getByRole("navigation", { name: /primary sidebar navigation/i })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: /^primary navigation$/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /command center/i })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Dashboard content")).toBeInTheDocument();
  });
});
