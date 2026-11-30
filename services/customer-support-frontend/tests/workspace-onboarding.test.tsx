import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { PropsWithChildren } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import OverviewPage from "@/app/dashboard/page";
import WorkspaceOnboardingPage from "@/app/onboarding/workspace/page";
import { tenantContextStore, tokenStore } from "@/lib/api/auth";
import { AuthProvider } from "@/providers/auth-provider";
import type { CommandCenter, InboxListResponse } from "@/types/domain";
import { server } from "./test-server";

const replace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  usePathname: () => "/dashboard",
  useSearchParams: () => new URLSearchParams(""),
}));

vi.mock("@/components/charts/analytics-charts", () => ({
  TrendChart: () => <div data-testid="trend-chart" />,
  DistributionChart: () => <div data-testid="distribution-chart" />,
}));

function wrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return function Wrapper({ children }: PropsWithChildren) {
    return (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
  };
}

function tenantContext(role = "administrator") {
  return {
    user_id: "owner-user",
    tenant_id: "tenant-created",
    tenant_slug: "acme-support",
    tenant_status: "active",
    membership_id: "membership-created",
    role,
    permissions: ["tickets:read", "employees:read"],
  };
}

function tenantHandoff() {
  const context = tenantContext();
  return {
    memberships: [{
      tenant_id: context.tenant_id,
      tenant_slug: context.tenant_slug,
      tenant_status: context.tenant_status,
      membership_id: context.membership_id,
      role: context.role,
      permissions: context.permissions,
    }],
    membership_count: 1,
    default_tenant_id: context.tenant_id,
    requires_selection: false,
    no_workspace: false,
  };
}

function emptyInboxResponse(): InboxListResponse {
  return {
    items: [],
    page: 1,
    page_size: 6,
    total: 0,
    total_pages: 0,
  };
}

function createResponse() {
  return {
    tenant: {
      id: "tenant-created",
      name: "Acme Support",
      slug: "acme-support",
      status: "active",
      created_at: "2026-08-22T00:00:00Z",
      updated_at: "2026-08-22T00:00:00Z",
    },
    membership: {
      id: "membership-created",
      tenant_id: "tenant-created",
      user_id: "owner-user",
      role: "administrator",
      is_active: true,
      created_at: "2026-08-22T00:00:00Z",
      updated_at: "2026-08-22T00:00:00Z",
    },
    tenant_context: tenantContext(),
    onboarding: onboardingResponse(false),
  };
}

function onboardingResponse(complete: boolean) {
  const steps = [
    {
      key: "company",
      label: "Company profile",
      description: "Tell SupGent about your company.",
      complete: true,
      required: true,
      status: "completed",
      href: "/onboarding/workspace",
    },
    {
      key: "channel",
      label: "Support channel",
      description: "Connect where customers contact you.",
      complete: true,
      required: true,
      status: "completed",
      href: "/onboarding/workspace",
    },
    {
      key: "knowledge",
      label: "Knowledge",
      description: "Add company guidance SupGent can use.",
      complete,
      required: true,
      status: complete ? "completed" : "current",
      href: "/onboarding/workspace",
    },
    {
      key: "ai_agent",
      label: "SupGent AI",
      description: "Choose how SupGent should behave.",
      complete,
      required: true,
      status: complete ? "completed" : "pending",
      href: "/onboarding/workspace",
    },
    {
      key: "handoff",
      label: "Human handoff",
      description: "Choose when a person should take over.",
      complete,
      required: true,
      status: complete ? "completed" : "pending",
      href: "/onboarding/workspace",
    },
    {
      key: "test",
      label: "Test SupGent",
      description: "Run a safe setup test before launch.",
      complete,
      required: true,
      status: complete ? "completed" : "pending",
      href: "/onboarding/workspace",
    },
    {
      key: "team",
      label: "Invite your team",
      description: "Invite support agents and supervisors now or later.",
      complete: false,
      required: false,
      status: "optional",
      href: "/dashboard/employees",
    },
  ];
  return {
    tenant: {
      id: "tenant-created",
      name: "Acme Support",
      slug: "acme-support",
      status: "active",
      created_at: "2026-08-22T00:00:00Z",
      updated_at: "2026-08-22T00:00:00Z",
    },
    membership: tenantHandoff().memberships[0],
    steps,
    completed_steps: complete ? 6 : 2,
    total_steps: 6,
    can_launch: complete,
    complete,
    current_step: complete ? "launch" : "knowledge",
    readiness_score: complete ? 100 : 33,
    status: complete ? "ready" : "in_progress",
    blocking_reasons: complete ? [] : ["Knowledge, AI, handoff, and test are still required."],
    generated_at: "2026-08-22T00:00:00Z",
    subscription: null,
  };
}

function commandCenterResponse(): CommandCenter {
  return {
    workspace: {
      name: "Acme Support",
      plan: "business",
      subscription_status: "trialing",
      trial_days_remaining: 14,
      launched: false,
      ai_enabled: true,
    },
    operations: {
      open_conversations: 0,
      ai_handling_now: 0,
      human_handling_now: 0,
      waiting_customer: 0,
      waiting_approval: 0,
      handoff_pending: 0,
      sla_risks: 0,
    },
    ai_performance: {
      autonomous_resolution_rate: null,
      handoff_rate: 0,
      policy_blocked: 0,
      execution_failures: 0,
    },
    queues: [
      {
        queue_id: "00000000-0000-0000-0000-000000000101",
        queue_name: "general_support",
        display_name: "General Support",
        active: 0,
        ai: 0,
        human: 0,
        waiting_approval: 0,
        sla_risks: 0,
        ai_handling_mode: "ai_allowed",
        ai_enabled: true,
        active_assignments: 0,
        available_agents: 0,
        busy_agents: 0,
        capacity_total: 0,
        capacity_used: 0,
        capacity_remaining: 0,
      },
    ],
    recent_activity: [],
    attention: [
      {
        type: "setup",
        severity: "medium",
        title: "Invite your team",
        count: 1,
        action_key: "open_team",
      },
    ],
    period: {
      start_at: "2026-07-25T00:00:00Z",
      end_at: "2026-08-24T00:00:00Z",
    },
  };
}

function mockSetupCenter(overrides: {
  complete?: boolean;
  channels?: unknown[];
  knowledgeReady?: boolean;
  simulationReady?: boolean;
  launchStatus?: number;
} = {}) {
  const complete = overrides.complete ?? false;
  server.use(
    http.get("http://127.0.0.1:8000/onboarding", () =>
      HttpResponse.json(onboardingResponse(complete)),
    ),
    http.get("http://127.0.0.1:8000/channels", () =>
      HttpResponse.json(overrides.channels ?? []),
    ),
    http.get("http://127.0.0.1:8000/knowledge/readiness", () =>
      HttpResponse.json({
        ready: overrides.knowledgeReady ?? false,
        reason: overrides.knowledgeReady ? "Knowledge is ready." : "Add usable company knowledge.",
        active_documents: overrides.knowledgeReady ? 1 : 0,
        usable_documents: overrides.knowledgeReady ? 1 : 0,
        embedded_chunks: overrides.knowledgeReady ? 3 : 0,
        usable_chunks: overrides.knowledgeReady ? 3 : 0,
      }),
    ),
    http.get("http://127.0.0.1:8000/ai/configuration", () =>
      HttpResponse.json({
        id: "ai-settings-1",
        tenant_id: "tenant-created",
        display_name: "SupGent AI",
        enabled_for_new_conversations: true,
        default_autonomy_level: "approval_gated",
        tone: "professional",
        primary_language: "English",
        response_style: "concise",
        require_citations_when_available: true,
        allow_proactive_messages: false,
        max_runtime_seconds: 60,
        max_tool_iterations: 5,
        effective_enabled: true,
        effective_ai_mode: "enabled",
        workspace_ai_enabled: true,
        master_ai_state_acknowledged_at: null,
        configured_at: complete ? "2026-08-22T00:00:00Z" : null,
        ready: complete,
        reason: complete ? "AI is configured." : "Configure SupGent AI.",
        blocking_reason: null,
      }),
    ),
    http.get("http://127.0.0.1:8000/workspace/ai-configuration", () =>
      HttpResponse.json({
        tenant_id: "tenant-created",
        ai_enabled: true,
        effective_ai_mode: "enabled",
        blocking_reason: null,
      }),
    ),
    http.get("http://127.0.0.1:8000/ai/action-policies", () =>
      HttpResponse.json([
        {
          id: "policy-1",
          tenant_id: "tenant-created",
          action_type: "refund_recommendation",
          autonomy_level: "approval_gated",
          effective_autonomy_level: "approval_gated",
          is_enabled: true,
          effective_enabled: true,
          approval_required: true,
          approval_threshold: null,
          effective_ai_mode: "enabled",
          reason: "Approval gated.",
        },
      ]),
    ),
    http.get("http://127.0.0.1:8000/handoff-policy", () =>
      HttpResponse.json({
        id: "handoff-1",
        tenant_id: "tenant-created",
        enabled: true,
        default_queue_id: "queue-1",
        default_queue_name: "General Support",
        handoff_on_customer_request: true,
        handoff_on_tool_failure: true,
        handoff_on_ai_error: true,
        handoff_on_approval_required: true,
        low_confidence_threshold: 0.65,
        notes: null,
        configured_at: complete ? "2026-08-22T00:00:00Z" : null,
        ready: complete,
        reason: complete ? "Handoff is configured." : "Choose handoff defaults.",
      }),
    ),
    http.get("http://127.0.0.1:8000/assignments/queues", () =>
      HttpResponse.json([
        {
          id: "queue-1",
          tenant_id: "tenant-created",
          name: "General Support",
          description: null,
          is_active: true,
          created_at: "2026-08-22T00:00:00Z",
          updated_at: "2026-08-22T00:00:00Z",
          assignment_strategy: "round_robin",
          priority_weight: 1,
          max_concurrent_tickets: null,
          sla_minutes: null,
          metadata: {},
        },
      ]),
    ),
    http.get("http://127.0.0.1:8000/simulations/readiness", () =>
      HttpResponse.json({
        ready: overrides.simulationReady ?? false,
        reason: overrides.simulationReady ? "Test passed." : "Run a successful setup test.",
        completed_runs: overrides.simulationReady ? 1 : 0,
        successful_runs: overrides.simulationReady ? 1 : 0,
        latest_success_at: overrides.simulationReady ? "2026-08-22T00:00:00Z" : null,
      }),
    ),
    http.get("http://127.0.0.1:8000/subscription", () =>
      HttpResponse.json({
        id: "subscription-1",
        tenant_id: "tenant-created",
        plan: "business",
        status: "trialing",
        trial_days_remaining: 14,
        trial_started_at: "2026-08-22T00:00:00Z",
        trial_ends_at: "2026-09-05T00:00:00Z",
        billing_provider: null,
        billing_customer_id: null,
        billing_subscription_id: null,
        current_period_start: null,
        current_period_end: null,
        cancel_at_period_end: false,
        created_at: "2026-08-22T00:00:00Z",
        updated_at: "2026-08-22T00:00:00Z",
      }),
    ),
    http.get("http://127.0.0.1:8000/entitlements", () =>
      HttpResponse.json({
        plan: "business",
        status: "trialing",
        subscription_status: "trialing",
        trial_days_remaining: 14,
        trial_ends_at: "2026-09-05T00:00:00Z",
        entitlements: { autonomous_ai: true },
        limits: {},
      }),
    ),
    http.post("http://127.0.0.1:8000/onboarding/launch", () =>
      overrides.launchStatus === 422
        ? HttpResponse.json({ detail: "Setup is incomplete." }, { status: 422 })
        : HttpResponse.json({
            launched: true,
            launched_at: "2026-08-22T00:00:00Z",
            ai_enabled: true,
            readiness_score: 100,
            status: "completed",
            next_url: "/dashboard/command-center",
          }),
    ),
  );
}

function mockAnalytics() {
  server.use(
    http.get("http://127.0.0.1:8000/analytics/overview", () =>
      HttpResponse.json({
        open_tickets: 0,
        unassigned_open_tickets: 0,
        average_resolution_time_seconds: null,
      }),
    ),
    http.get("http://127.0.0.1:8000/analytics/tickets", () =>
      HttpResponse.json({
        waiting_for_customer: 0,
        creation_trend: [],
        by_status: {},
        unresolved_age_buckets: {},
      }),
    ),
    http.get("http://127.0.0.1:8000/analytics/sla", () =>
      HttpResponse.json({
        active_at_risk_tickets: 0,
        warnings: 0,
        breaches: 0,
        average_time_overdue: null,
      }),
    ),
    http.get("http://127.0.0.1:8000/analytics/queues", () =>
      HttpResponse.json({ queues: [] }),
    ),
    http.get("http://127.0.0.1:8000/analytics/agent-runs", () =>
      HttpResponse.json({ runs_by_intent: {}, runs_by_risk_level: {} }),
    ),
    http.get("http://127.0.0.1:8000/analytics/approvals", () =>
      HttpResponse.json({ pending: 0, approved: 0, rejected: 0 }),
    ),
  );
}

describe("workspace owner onboarding", () => {
  beforeEach(() => {
    replace.mockReset();
    tokenStore.clear();
    tenantContextStore.clear();
  });

  it("offers workspace creation instead of a dead end for zero-workspace identities", async () => {
    tokenStore.set("zero-workspace-token");
    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: {
            id: "owner-user",
            email: "owner@example.com",
            full_name: "Owner User",
            role: "customer",
            is_active: true,
            created_at: "2026-08-22T00:00:00Z",
            updated_at: "2026-08-22T00:00:00Z",
          },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json({
          memberships: [],
          membership_count: 0,
          default_tenant_id: null,
          requires_selection: false,
          no_workspace: true,
        }),
      ),
    );

    render(
      <AuthProvider>
        <div>Dashboard child</div>
      </AuthProvider>,
      { wrapper: wrapper() },
    );

    expect(await screen.findByText("No workspace available")).toBeInTheDocument();
    expect(screen.queryByText("Dashboard child")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /create workspace/i })).toHaveAttribute(
      "href",
      "/onboarding/workspace",
    );
  });

  it("validates workspace input before calling the API", async () => {
    tokenStore.set("owner-token");
    let createCalls = 0;
    server.use(
      http.post("http://127.0.0.1:8000/workspaces", () => {
        createCalls += 1;
        return HttpResponse.json(createResponse(), { status: 201 });
      }),
    );

    render(<WorkspaceOnboardingPage />, { wrapper: wrapper() });
    await userEvent.click(screen.getByRole("button", { name: /create workspace/i }));

    expect(await screen.findByText("Enter your company or workspace name.")).toBeInTheDocument();
    expect(createCalls).toBe(0);
  });

  it("creates the workspace, refreshes membership/context, selects the new tenant, and opens dashboard", async () => {
    tokenStore.set("owner-token");
    const user = userEvent.setup();
    const calls: string[] = [];
    let releaseCreate: () => void = () => {
      throw new Error("Workspace creation gate was not initialized.");
    };
    const createGate = new Promise<void>((resolve) => {
      releaseCreate = resolve;
    });

    server.use(
      http.post("http://127.0.0.1:8000/workspaces", async ({ request }) => {
        calls.push("create");
        const body = await request.json() as Record<string, unknown>;
        expect(body).toEqual({ name: "Acme Support", slug: "acme-support" });
        await createGate;
        return HttpResponse.json(createResponse(), { status: 201 });
      }),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () => {
        calls.push("memberships");
        return HttpResponse.json(tenantHandoff());
      }),
      http.get("http://127.0.0.1:8000/auth/tenant-context", ({ request }) => {
        calls.push(request.headers.get("x-tenant-id") ?? "missing-tenant");
        return HttpResponse.json(tenantContext());
      }),
    );

    render(<WorkspaceOnboardingPage />, { wrapper: wrapper() });
    await user.type(screen.getByLabelText(/workspace or company name/i), "Acme Support");
    await user.type(screen.getByLabelText(/slug/i), "acme-support");
    await user.click(screen.getByRole("button", { name: /create workspace/i }));

    expect(await screen.findByText(/creating workspace/i)).toBeInTheDocument();
    releaseCreate();

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/onboarding/workspace"));
    expect(tenantContextStore.getTenantId()).toBe("tenant-created");
    expect(calls).toEqual(["create", "memberships", "tenant-created"]);
  });

  it("shows a safe error and keeps tenant selection clear when creation fails", async () => {
    tokenStore.set("owner-token");
    server.use(
      http.post("http://127.0.0.1:8000/workspaces", () =>
        HttpResponse.json(
          { detail: "A workspace with a similar slug already exists. Choose another name." },
          { status: 409 },
        ),
      ),
    );

    render(<WorkspaceOnboardingPage />, { wrapper: wrapper() });
    fireEvent.change(screen.getByLabelText(/workspace or company name/i), {
      target: { value: "Acme Support" },
    });
    await userEvent.click(screen.getByRole("button", { name: /create workspace/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("similar slug");
    expect(tenantContextStore.getTenantId()).toBeNull();
    expect(replace).not.toHaveBeenCalledWith("/dashboard");
  });

  it("renders the empty-workspace command center from the backend snapshot", async () => {
    tokenStore.set("owner-token");
    mockAnalytics();
    server.use(
      http.get("http://127.0.0.1:8000/auth/me", () =>
        HttpResponse.json({
          user: {
            id: "owner-user",
            email: "owner@example.com",
            full_name: "Owner User",
            role: "customer",
            is_active: true,
            created_at: "2026-08-22T00:00:00Z",
            updated_at: "2026-08-22T00:00:00Z",
          },
        }),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-memberships", () =>
        HttpResponse.json(tenantHandoff()),
      ),
      http.get("http://127.0.0.1:8000/auth/tenant-context", () =>
        HttpResponse.json(tenantContext("administrator")),
      ),
      http.get("http://127.0.0.1:8000/onboarding", () =>
        HttpResponse.json(onboardingResponse(false)),
      ),
      http.get("http://127.0.0.1:8000/dashboard/command-center", () =>
        HttpResponse.json(commandCenterResponse()),
      ),
      http.get("http://127.0.0.1:8000/dashboard/inbox", () =>
        HttpResponse.json(emptyInboxResponse()),
      ),
    );

    render(
      <AuthProvider>
        <OverviewPage />
      </AuthProvider>,
      { wrapper: wrapper() },
    );

    expect(await screen.findByText("Acme Support")).toBeInTheDocument();
    expect(screen.getByText("Command Center")).toBeInTheDocument();
    expect(screen.getByText("Trial · 14 days remaining")).toBeInTheDocument();
    expect(screen.getByText("Workspace setup still in progress")).toBeInTheDocument();
    expect(screen.getAllByText("AI enabled").length).toBeGreaterThan(0);
    expect(screen.getByText("No active support conversations yet.")).toBeInTheDocument();
    expect(screen.getByText("General Support")).toBeInTheDocument();
    expect(screen.getByText("No AI execution activity yet. Activity will appear here once SupGent starts helping with conversations.")).toBeInTheDocument();
  });

  it("resumes a backend-driven Setup Center with progress, current step, optional team, and locked launch", async () => {
    tokenStore.set("owner-token");
    tenantContextStore.setTenantId("tenant-created");
    mockSetupCenter();

    render(<WorkspaceOnboardingPage />, { wrapper: wrapper() });

    expect(await screen.findByRole("heading", { name: "Set up SupGent" })).toBeInTheDocument();
    expect(screen.getByText("2 of 6 required steps complete")).toBeInTheDocument();
    expect(screen.getByText("33%")).toBeInTheDocument();
    expect(screen.getAllByText("Knowledge").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Optional").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /launch supgent/i })).toBeDisabled();
    expect(screen.getByText("Business trial · 14 days remaining")).toBeInTheDocument();
  });

  it("saves company profile through the onboarding contract and refreshes setup", async () => {
    tokenStore.set("owner-token");
    tenantContextStore.setTenantId("tenant-created");
    const user = userEvent.setup();
    let savedBody: Record<string, unknown> | null = null;
    mockSetupCenter();
    server.use(
      http.put("http://127.0.0.1:8000/onboarding/company", async ({ request }) => {
        savedBody = await request.json() as Record<string, unknown>;
        return HttpResponse.json({
          company: {
            id: "company-1",
            tenant_id: "tenant-created",
            website: "https://acme.com",
            company_domain: "acme.com",
            domain_verification_status: "unverified",
            domain_verified_at: null,
            industry: "Retail",
            company_size: "11-50",
            country: "United States",
            timezone: "America/New_York",
            primary_language: "English",
            monthly_support_volume: 500,
            logo_url: null,
            created_at: "2026-08-22T00:00:00Z",
            updated_at: "2026-08-22T00:00:00Z",
          },
          onboarding: onboardingResponse(false),
        });
      }),
    );

    render(<WorkspaceOnboardingPage />, { wrapper: wrapper() });

    await user.type(await screen.findByLabelText("Website"), "https://acme.com");
    await user.type(screen.getByLabelText("Industry"), "Retail");
    await user.type(screen.getByLabelText("Company size"), "11-50");
    await user.type(screen.getByLabelText("Country"), "United States");
    await user.clear(screen.getByLabelText("Timezone"));
    await user.type(screen.getByLabelText("Timezone"), "America/New_York");
    await user.clear(screen.getByLabelText("Monthly support volume"));
    await user.type(screen.getByLabelText("Monthly support volume"), "500");
    await user.click(screen.getByRole("button", { name: /save and refresh setup/i }));

    await waitFor(() => expect(savedBody).toMatchObject({
      website: "https://acme.com",
      industry: "Retail",
      monthly_support_volume: 500,
    }));
    expect(await screen.findByText("Website status: Unverified")).toBeInTheDocument();
  });

  it("connects web chat truthfully while email remains provider setup pending", async () => {
    tokenStore.set("owner-token");
    tenantContextStore.setTenantId("tenant-created");
    const user = userEvent.setup();
    let connectCalled = false;
    let emailCreated = false;
    mockSetupCenter();
    server.use(
      http.get("http://127.0.0.1:8000/channels", () =>
        HttpResponse.json(emailCreated ? [{
          id: "channel-email",
          tenant_id: "tenant-created",
          name: "Email",
          display_name: "Email",
          type: "email",
          status: "pending",
          health: "pending",
          is_enabled: true,
          is_primary: false,
          configuration: {},
          public_identifier: "public-email",
          external_account_id: null,
          external_account_name: null,
          connected_at: null,
          disconnected_at: null,
          last_error: null,
          last_health_check_at: null,
          ai_eligible: false,
          ai_block_reason: "Provider connection required.",
          entitlement_available: true,
          entitlement_block_reason: null,
          created_at: "2026-08-22T00:00:00Z",
          updated_at: "2026-08-22T00:00:00Z",
        }] : []),
      ),
      http.post("http://127.0.0.1:8000/channels", async ({ request }) => {
        const body = await request.json() as Record<string, unknown>;
        if (body.type === "email") emailCreated = true;
        return HttpResponse.json({
          id: body.type === "web_chat" ? "channel-web" : "channel-email",
          tenant_id: "tenant-created",
          name: body.name,
          display_name: body.name,
          type: body.type,
          status: "pending",
          health: "pending",
          is_enabled: true,
          is_primary: body.type === "web_chat",
          configuration: {},
          public_identifier: "public-channel",
          external_account_id: null,
          external_account_name: null,
          connected_at: null,
          disconnected_at: null,
          last_error: null,
          last_health_check_at: null,
          ai_eligible: true,
          ai_block_reason: null,
          entitlement_available: true,
          entitlement_block_reason: null,
          created_at: "2026-08-22T00:00:00Z",
          updated_at: "2026-08-22T00:00:00Z",
        }, { status: 201 });
      }),
      http.post("http://127.0.0.1:8000/channels/channel-web/connect", () => {
        connectCalled = true;
        return HttpResponse.json({ channel: {} });
      }),
    );

    render(<WorkspaceOnboardingPage />, { wrapper: wrapper() });

    await user.click(await screen.findByRole("button", { name: /connect web chat/i }));
    await waitFor(() => expect(connectCalled).toBe(true));
    await user.click(screen.getByRole("button", { name: /add email channel/i }));
    expect(await screen.findByRole("button", { name: /provider setup pending/i })).toBeDisabled();
  });

  it("saves AI and handoff setup without exposing raw enum names as the primary UX", async () => {
    tokenStore.set("owner-token");
    tenantContextStore.setTenantId("tenant-created");
    const user = userEvent.setup();
    let aiSaved = false;
    let handoffSaved = false;
    mockSetupCenter();
    server.use(
      http.patch("http://127.0.0.1:8000/ai/configuration", () => {
        aiSaved = true;
        return HttpResponse.json({
          display_name: "SupGent AI",
          default_autonomy_level: "draft",
          tone: "friendly",
          primary_language: "English",
          response_style: "concise",
          enabled_for_new_conversations: true,
          require_citations_when_available: true,
          allow_proactive_messages: false,
          max_runtime_seconds: 60,
          max_tool_iterations: 5,
          effective_enabled: true,
          effective_ai_mode: "enabled",
          workspace_ai_enabled: true,
          ready: true,
          reason: "AI configured.",
          tenant_id: "tenant-created",
        });
      }),
      http.patch("http://127.0.0.1:8000/handoff-policy", () => {
        handoffSaved = true;
        return HttpResponse.json({
          id: "handoff-1",
          tenant_id: "tenant-created",
          enabled: true,
          default_queue_id: "queue-1",
          default_queue_name: "General Support",
          handoff_on_customer_request: true,
          handoff_on_tool_failure: true,
          handoff_on_ai_error: true,
          handoff_on_approval_required: true,
          low_confidence_threshold: 0.65,
          notes: null,
          configured_at: "2026-08-22T00:00:00Z",
          ready: true,
          reason: "Handoff configured.",
        });
      }),
    );

    render(<WorkspaceOnboardingPage />, { wrapper: wrapper() });

    expect((await screen.findAllByText("Approval required")).length).toBeGreaterThan(0);
    await user.selectOptions(screen.getByLabelText("Default autonomy"), "draft");
    expect(screen.getByText("SupGent prepares responses and action drafts for your team to review.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /save ai setup/i }));
    await waitFor(() => expect(aiSaved).toBe(true));
    await user.click(screen.getByRole("button", { name: /save handoff setup/i }));
    await waitFor(() => expect(handoffSaved).toBe(true));
  });

  it("runs setup simulation and launches only after backend readiness allows it", async () => {
    tokenStore.set("owner-token");
    tenantContextStore.setTenantId("tenant-created");
    const user = userEvent.setup();
    let simulationExecuted = false;
    mockSetupCenter({ complete: true, knowledgeReady: true, simulationReady: true });
    server.use(
      http.post("http://127.0.0.1:8000/simulations", () =>
        HttpResponse.json({
          id: "simulation-1",
          name: "SupGent setup test",
          seed: 2026,
          configuration: {},
          status: "created",
          scenario_count: 1,
          summary: {},
          created_at: "2026-08-22T00:00:00Z",
          started_at: null,
          completed_at: null,
        }, { status: 201 }),
      ),
      http.post("http://127.0.0.1:8000/simulations/simulation-1/execute", () => {
        simulationExecuted = true;
        return HttpResponse.json({
          id: "simulation-1",
          name: "SupGent setup test",
          seed: 2026,
          configuration: {},
          status: "passed",
          scenario_count: 1,
          summary: {},
          created_at: "2026-08-22T00:00:00Z",
          started_at: "2026-08-22T00:00:00Z",
          completed_at: "2026-08-22T00:01:00Z",
        });
      }),
    );

    render(<WorkspaceOnboardingPage />, { wrapper: wrapper() });

    expect(await screen.findByRole("button", { name: /launch supgent/i })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: /run setup test/i }));
    await waitFor(() => expect(simulationExecuted).toBe(true));
    await user.click(screen.getByRole("button", { name: /launch supgent/i }));
    expect(await screen.findByRole("heading", { name: "SupGent is ready" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /open command center/i })).toHaveAttribute("href", "/dashboard/command-center");
  });
});
