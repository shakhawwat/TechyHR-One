import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { PropsWithChildren } from "react";
import { useAgents } from "@/hooks/use-agents";
import { ApiError } from "@/lib/api/errors";
import { server } from "./test-server";
import { vi } from "vitest";
import OverviewPage from "@/app/dashboard/page";
import type { CommandCenter, InboxListResponse, SupervisorDashboard } from "@/types/domain";

let currentRole = "administrator";
const mockReplace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: mockReplace,
  }),
  usePathname: () => "/dashboard",
  useSearchParams: () => new URLSearchParams(""),
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({
    user: {
      id: "test-user-id",
      full_name: "Dashboard Tester",
      role: currentRole,
    },
  }),
}));

vi.mock("@/components/charts/analytics-charts", () => ({
  TrendChart: () => <div data-testid="trend-chart" />,
  DistributionChart: () => <div data-testid="distribution-chart" />,
}));

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: (count, error) =>
          count < 1 && !(error instanceof Error && error.name === "ApiError"),
        refetchOnWindowFocus: false,
      },
    },
  });
}

function wrapperFor(queryClient: QueryClient) {
  return function Wrapper({ children }: PropsWithChildren) {
    return (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
  };
}

type CommandCenterFixtureOverrides = Partial<
  Omit<CommandCenter, "workspace" | "operations" | "ai_performance" | "period">
> & {
  workspace?: Partial<CommandCenter["workspace"]>;
  operations?: Partial<CommandCenter["operations"]>;
  ai_performance?: Partial<CommandCenter["ai_performance"]>;
  period?: Partial<CommandCenter["period"]>;
};

function commandCenterFixture(
  overrides: CommandCenterFixtureOverrides = {},
): CommandCenter {
  const base: CommandCenter = {
    workspace: {
      name: "Acme Support",
      plan: "business",
      subscription_status: "trialing",
      trial_days_remaining: 14,
      launched: true,
      ai_enabled: true,
    },
    operations: {
      open_conversations: 42,
      ai_handling_now: 18,
      human_handling_now: 19,
      waiting_customer: 4,
      waiting_approval: 3,
      handoff_pending: 1,
      sla_risks: 5,
    },
    ai_performance: {
      autonomous_resolution_rate: null,
      handoff_rate: 0.18,
      policy_blocked: 4,
      execution_failures: 2,
    },
    queues: [
      {
        queue_id: "00000000-0000-0000-0000-000000000101",
        queue_name: "general_support",
        display_name: "General Support",
        active: 12,
        ai: 8,
        human: 4,
        waiting_approval: 3,
        sla_risks: 2,
        ai_handling_mode: "ai_allowed",
        ai_enabled: true,
        active_assignments: 6,
        available_agents: 2,
        busy_agents: 1,
        capacity_total: 10,
        capacity_used: 6,
        capacity_remaining: 4,
      },
    ],
    recent_activity: [
      {
        event: "execution.completed",
        label: "Refund eligibility checked",
        conversation_id: "00000000-0000-0000-0000-000000000201",
        ticket_id: "00000000-0000-0000-0000-000000000301",
        execution_id: "00000000-0000-0000-0000-000000000401",
        status: "completed",
        occurred_at: new Date().toISOString(),
      },
    ],
    attention: [
      {
        type: "approval",
        severity: "high",
        title: "Approvals waiting",
        count: 3,
        action_key: "open_approvals",
      },
    ],
    period: {
      start_at: "2026-07-25T00:00:00Z",
      end_at: "2026-08-24T00:00:00Z",
    },
  };

  return {
    ...base,
    ...overrides,
    workspace: { ...base.workspace, ...overrides.workspace },
    operations: { ...base.operations, ...overrides.operations },
    ai_performance: { ...base.ai_performance, ...overrides.ai_performance },
    queues: overrides.queues ?? base.queues,
    recent_activity: overrides.recent_activity ?? base.recent_activity,
    attention: overrides.attention ?? base.attention,
    period: { ...base.period, ...overrides.period },
  };
}

type SupervisorFixtureOverrides = Partial<
  Omit<SupervisorDashboard, "workload" | "approvals" | "sla" | "handoffs" | "ai" | "period">
> & {
  workload?: Partial<SupervisorDashboard["workload"]>;
  approvals?: Partial<SupervisorDashboard["approvals"]>;
  sla?: Partial<SupervisorDashboard["sla"]>;
  handoffs?: Partial<SupervisorDashboard["handoffs"]>;
  ai?: Partial<SupervisorDashboard["ai"]>;
  period?: Partial<SupervisorDashboard["period"]>;
};

function supervisorFixture(overrides: SupervisorFixtureOverrides = {}): SupervisorDashboard {
  const base: SupervisorDashboard = {
    workload: {
      active_conversations: 24,
      active_agents: 9,
      available_agents: 6,
    },
    approvals: {
      waiting: 3,
      urgent: 1,
    },
    sla: {
      at_risk: 4,
      breached: 2,
    },
    handoffs: {
      pending: 2,
    },
    ai: {
      handling_now: 11,
      blocked: 1,
      failures: 2,
    },
    queues: [
      {
        queue_id: "00000000-0000-0000-0000-000000000101",
        queue_name: "general_support",
        display_name: "General Support",
        active: 18,
        ai: 11,
        human: 7,
        waiting_approval: 2,
        sla_risks: 2,
        ai_handling_mode: "ai_allowed",
        ai_enabled: true,
        active_assignments: 7,
        available_agents: 3,
        busy_agents: 2,
        capacity_total: 12,
        capacity_used: 9,
        capacity_remaining: 3,
      },
    ],
    attention: [
      {
        type: "approval",
        severity: "high",
        title: "Approvals waiting",
        count: 3,
        action_key: "open_approvals",
      },
      {
        type: "handoff",
        severity: "warning",
        title: "Handoffs need assignment",
        count: 2,
        action_key: "open_handoffs",
      },
    ],
    period: {
      start_at: "2026-07-25T00:00:00Z",
      end_at: "2026-08-24T00:00:00Z",
    },
  };

  return {
    ...base,
    ...overrides,
    workload: { ...base.workload, ...overrides.workload },
    approvals: { ...base.approvals, ...overrides.approvals },
    sla: { ...base.sla, ...overrides.sla },
    handoffs: { ...base.handoffs, ...overrides.handoffs },
    ai: { ...base.ai, ...overrides.ai },
    queues: overrides.queues ?? base.queues,
    attention: overrides.attention ?? base.attention,
    period: { ...base.period, ...overrides.period },
  };
}

function inboxFixture(overrides: Partial<InboxListResponse> = {}): InboxListResponse {
  const base: InboxListResponse = {
    page: 1,
    page_size: 6,
    total: 1,
    total_pages: 1,
    items: [
      {
        ticket_id: "00000000-0000-0000-0000-000000000501",
        ticket_number: "SO-1001",
        conversation_id: "00000000-0000-0000-0000-000000000601",
        customer_id: "00000000-0000-0000-0000-000000000701",
        customer_name: "Mina Patel",
        customer_email: "mina@example.com",
        latest_message_preview: "Can someone verify the replacement shipment?",
        latest_message_timestamp: "2026-08-24T10:00:00Z",
        updated_at: "2026-08-24T10:00:00Z",
        channel: "email",
        support_channel_id: null,
        support_channel_name: null,
        queue_id: "00000000-0000-0000-0000-000000000101",
        queue_name: "General Support",
        priority: "high",
        status: "open",
        runtime_state: "handoff_requested",
        owner_type: "human",
        assigned_agent_id: null,
        assigned_agent_name: null,
        handoff_state: "pending",
        ai_activity_state: null,
        sla_status: "at_risk",
        waiting_approval: true,
        unread: true,
        tags: ["replacement"],
      },
    ],
  };

  return {
    ...base,
    ...overrides,
    items: overrides.items ?? base.items,
  };
}

describe("dashboard API contract", () => {
  it("uses the registered assignment agent endpoint instead of /agents", async () => {
    let assignmentCalls = 0;
    let legacyCalls = 0;

    server.use(
      http.get("http://127.0.0.1:8000/assignments/agents", () => {
        assignmentCalls += 1;
        return HttpResponse.json([]);
      }),
      http.get("http://127.0.0.1:8000/agents", () => {
        legacyCalls += 1;
        return HttpResponse.json({ detail: "Not Found" }, { status: 404 });
      }),
    );

    const queryClient = createQueryClient();
    const { result } = renderHook(() => useAgents(), {
      wrapper: wrapperFor(queryClient),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(assignmentCalls).toBe(1);
    expect(legacyCalls).toBe(0);
  });

  it("does not automatically retry 404 ApiError failures", async () => {
    let calls = 0;
    server.use(
      http.get("http://127.0.0.1:8000/assignments/agents", () => {
        calls += 1;
        return HttpResponse.json({ detail: "Not Found" }, { status: 404 });
      }),
    );

    const queryClient = createQueryClient();
    const { result } = renderHook(() => useAgents(), {
      wrapper: wrapperFor(queryClient),
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error).toBeInstanceOf(ApiError);
    expect(calls).toBe(1);
  });

  it("performs exactly one deliberate retry when refetch is requested", async () => {
    let calls = 0;
    server.use(
      http.get("http://127.0.0.1:8000/assignments/agents", () => {
        calls += 1;
        return HttpResponse.json({ detail: "Not Found" }, { status: 404 });
      }),
    );

    const queryClient = createQueryClient();
    const { result } = renderHook(() => useAgents(), {
      wrapper: wrapperFor(queryClient),
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    await result.current.refetch();

    expect(calls).toBe(2);
  });
});

describe("OverviewPage role splits & Company Overview rendering", () => {
  beforeEach(() => {
    currentRole = "administrator";
    mockReplace.mockClear();

    server.use(
      http.get("http://127.0.0.1:8000/dashboard/command-center", () => {
        return HttpResponse.json(commandCenterFixture());
      }),
      http.get("http://127.0.0.1:8000/dashboard/inbox", () => {
        return HttpResponse.json(inboxFixture());
      }),
    );

    // Set up default fallback handlers for supervisor dashboard analytics endpoints.
    server.use(
      http.get("http://127.0.0.1:8000/analytics/overview", () => {
        return HttpResponse.json({
          open_tickets: 42,
          unassigned_open_tickets: 7,
          average_resolution_time_seconds: 3600,
        });
      }),
      http.get("http://127.0.0.1:8000/analytics/tickets", () => {
        return HttpResponse.json({
          waiting_for_customer: 12,
          creation_trend: [],
          by_status: {},
          unresolved_age_buckets: {},
        });
      }),
      http.get("http://127.0.0.1:8000/analytics/sla", () => {
        return HttpResponse.json({
          active_at_risk_tickets: 3,
          warnings: 1,
          breaches: 2,
          average_time_overdue: 120,
        });
      }),
      http.get("http://127.0.0.1:8000/analytics/queues", () => {
        return HttpResponse.json({
          queues: [
            {
              queue_id: "q1",
              queue_name: "tenant_queue_billing_support",
              capacity_used: 4,
              capacity_total: 10,
              available_agents: 2,
              busy_agents: 0,
            },
          ],
        });
      }),
      http.get("http://127.0.0.1:8000/analytics/agent-runs", () => {
        return HttpResponse.json({
          runs_by_intent: {},
          runs_by_risk_level: {},
        });
      }),
      http.get("http://127.0.0.1:8000/analytics/approvals", () => {
        return HttpResponse.json({
          pending: 1,
          approved: 5,
          rejected: 0,
        });
      }),
    );
  });

  it("renders the Administrator Command Center from the single backend snapshot", async () => {
    const calls: Record<string, number> = {
      commandCenter: 0,
      inbox: 0,
      oldAnalytics: 0,
    };
    server.use(
      http.get("http://127.0.0.1:8000/dashboard/command-center", () => {
        calls.commandCenter += 1;
        return HttpResponse.json(commandCenterFixture());
      }),
      http.get("http://127.0.0.1:8000/dashboard/inbox", ({ request }) => {
        calls.inbox += 1;
        const url = new URL(request.url);
        expect(url.searchParams.get("page")).toBe("1");
        expect(url.searchParams.get("page_size")).toBe("6");
        return HttpResponse.json(inboxFixture());
      }),
      http.get("http://127.0.0.1:8000/analytics/:name", () => {
        calls.oldAnalytics += 1;
        return HttpResponse.json({ detail: "Old analytics should not be required" }, { status: 500 });
      }),
    );
    const queryClient = createQueryClient();
    render(<OverviewPage />, { wrapper: wrapperFor(queryClient) });

    expect(await screen.findByText("Open conversations")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("AI handling now")).toBeInTheDocument();
    expect(screen.getAllByText("18").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Waiting approval")).toBeInTheDocument();
    expect(screen.getAllByText("3")[0]).toBeInTheDocument();
    expect(screen.getByText("SupGent AI")).toBeInTheDocument();
    expect(screen.getByText("Operational mix")).toBeInTheDocument();
    expect(screen.getByText("Priority work")).toBeInTheDocument();
    expect(await screen.findByText("Mina Patel")).toBeInTheDocument();
    expect(screen.getByText("SO-1001")).toBeInTheDocument();
    expect(screen.getByText("Showing 1 of 1 inbox conversations.")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /open inbox/i })[0]).toHaveAttribute("href", "/dashboard/tickets");
    expect(screen.getByText("Channel distribution is not included in the Command Center snapshot.")).toBeInTheDocument();
    expect(screen.getByText("Knowledge document counts are not included in this snapshot.")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Business")).toBeInTheDocument();
    expect(screen.getByText("Trial · 14 days remaining")).toBeInTheDocument();
    expect(screen.getByText("Approvals waiting")).toBeInTheDocument();
    expect(screen.getAllByText("General Support").length).toBeGreaterThan(0);
    expect(screen.getByText("Refund eligibility checked")).toBeInTheDocument();
    expect(screen.queryByText(/supervisor attention/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/needs your response/i)).not.toBeInTheDocument();
    expect(calls).toEqual({
      commandCenter: 1,
      inbox: 1,
      oldAnalytics: 0,
    });
    expect(screen.queryByText(/backend state/i)).not.toBeInTheDocument();
    expect(screen.queryByTestId("trend-chart")).not.toBeInTheDocument();
    expect(screen.queryByTestId("distribution-chart")).not.toBeInTheDocument();
  });

  it("renders a polished command-center zero state", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/dashboard/command-center", () => {
        return HttpResponse.json(
          commandCenterFixture({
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
            attention: [],
            recent_activity: [],
          }),
        );
      }),
      http.get("http://127.0.0.1:8000/dashboard/inbox", () => {
        return HttpResponse.json(inboxFixture({ items: [], total: 0, total_pages: 0 }));
      }),
    );
    const queryClient = createQueryClient();
    render(<OverviewPage />, { wrapper: wrapperFor(queryClient) });

    expect(await screen.findByText("No active support conversations yet.")).toBeInTheDocument();
    expect(screen.getByText("SupGent is ready when conversations arrive.")).toBeInTheDocument();
    expect(screen.getByText("Nothing needs your attention")).toBeInTheDocument();
    expect(await screen.findByText("No priority work is waiting.")).toBeInTheDocument();
    expect(screen.getByText(/No AI execution activity yet/i)).toBeInTheDocument();
  });

  it("shows paused AI and retries command-center errors", async () => {
    let calls = 0;
    server.use(
      http.get("http://127.0.0.1:8000/dashboard/command-center", () => {
        calls += 1;
        if (calls === 1) {
          return HttpResponse.json({ detail: "Unavailable" }, { status: 503 });
        }
        return HttpResponse.json(
          commandCenterFixture({
            workspace: {
              ai_enabled: false,
            },
          }),
        );
      }),
    );
    const queryClient = createQueryClient();
    render(<OverviewPage />, { wrapper: wrapperFor(queryClient) });

    expect(await screen.findByText("The command center snapshot is unavailable right now.")).toBeInTheDocument();
    screen.getByRole("button", { name: /retry/i }).click();
    expect(await screen.findByText("Paused")).toBeInTheDocument();
    expect(calls).toBe(2);
  });

  it("renders the Supervisor dashboard from GET /dashboard/supervisor without old analytics stitching", async () => {
    currentRole = "supervisor";
    const calls: Record<string, number> = {
      supervisor: 0,
      inbox: 0,
      oldAnalytics: 0,
    };
    server.use(
      http.get("http://127.0.0.1:8000/dashboard/supervisor", ({ request }) => {
        calls.supervisor += 1;
        const url = new URL(request.url);
        expect(url.searchParams.get("start_at")).toBeTruthy();
        expect(url.searchParams.get("end_at")).toBeTruthy();
        return HttpResponse.json(supervisorFixture());
      }),
      http.get("http://127.0.0.1:8000/dashboard/inbox", () => {
        calls.inbox += 1;
        return HttpResponse.json(inboxFixture());
      }),
      http.get("http://127.0.0.1:8000/analytics/:name", () => {
        calls.oldAnalytics += 1;
        return HttpResponse.json({ detail: "Old analytics should not be required" }, { status: 500 });
      }),
    );
    const queryClient = createQueryClient();
    render(<OverviewPage />, { wrapper: wrapperFor(queryClient) });

    expect(await screen.findByRole("heading", { name: "Command Center" })).toBeInTheDocument();
    expect(screen.getByText("Attention center")).toBeInTheDocument();
    expect(screen.getByText(/Dashboard, 5 items need your attention/i)).toBeInTheDocument();
    expect(screen.getByText("Operational mix")).toBeInTheDocument();
    expect(screen.getByText("Priority work")).toBeInTheDocument();
    expect(await screen.findByText("Mina Patel")).toBeInTheDocument();
    expect(screen.getByText("Approvals waiting")).toBeInTheDocument();
    expect(screen.getByText("Handoffs need assignment")).toBeInTheDocument();
    expect(screen.getByText("Workload and capacity")).toBeInTheDocument();
    expect(screen.getByText("Approval operations")).toBeInTheDocument();
    expect(screen.getByText("Handoff operations")).toBeInTheDocument();
    expect(screen.getByText("SLA operations")).toBeInTheDocument();
    expect(screen.getByText("SupGent AI impact")).toBeInTheDocument();
    expect(screen.getByText("Queue operations")).toBeInTheDocument();
    expect(screen.getAllByText("General Support").length).toBeGreaterThan(0);
    expect(screen.getAllByText("24").length).toBeGreaterThan(0);
    expect(screen.getAllByText("3").length).toBeGreaterThan(0);
    expect(screen.getAllByText("2").length).toBeGreaterThan(0);
    expect(screen.getAllByText("11").length).toBeGreaterThan(0);
    await waitFor(() => {
      expect(calls).toEqual({
        supervisor: 1,
        inbox: 1,
        oldAnalytics: 0,
      });
    });
    expect(screen.queryByText(/backend state/i)).not.toBeInTheDocument();
  });

  it("renders supervisor zero states from an empty aggregate snapshot", async () => {
    currentRole = "supervisor";
    server.use(
      http.get("http://127.0.0.1:8000/dashboard/supervisor", () =>
        HttpResponse.json(
          supervisorFixture({
            workload: {
              active_conversations: 0,
              active_agents: 0,
              available_agents: 0,
            },
            approvals: {
              waiting: 0,
              urgent: 0,
            },
            sla: {
              at_risk: 0,
              breached: 0,
            },
            handoffs: {
              pending: 0,
            },
            ai: {
              handling_now: 0,
              blocked: 0,
              failures: 0,
            },
            attention: [],
            queues: [],
          }),
        ),
      ),
      http.get("http://127.0.0.1:8000/dashboard/inbox", () => {
        return HttpResponse.json(inboxFixture({ items: [], total: 0, total_pages: 0 }));
      }),
    );
    const queryClient = createQueryClient();
    render(<OverviewPage />, { wrapper: wrapperFor(queryClient) });

    expect(await screen.findByText("Nothing needs intervention right now.")).toBeInTheDocument();
    expect(await screen.findByText("No priority work is waiting.")).toBeInTheDocument();
    expect(screen.getByText("No active support workload yet.")).toBeInTheDocument();
    expect(screen.getByText("No approvals waiting.")).toBeInTheDocument();
    expect(screen.getByText("No handoffs need attention.")).toBeInTheDocument();
    expect(screen.getByText("All queues are within SLA.")).toBeInTheDocument();
    expect(screen.getByText("No AI operational pressure in this snapshot.")).toBeInTheDocument();
    expect(screen.getByText("No queue workload is active yet.")).toBeInTheDocument();
  });

  it("shows contained supervisor dashboard error with retry", async () => {
    currentRole = "supervisor";
    let calls = 0;
    server.use(
      http.get("http://127.0.0.1:8000/dashboard/supervisor", () => {
        calls += 1;
        if (calls === 1) {
          return HttpResponse.json({ detail: "Unavailable" }, { status: 503 });
        }
        return HttpResponse.json(supervisorFixture());
      }),
    );
    const queryClient = createQueryClient();
    render(<OverviewPage />, { wrapper: wrapperFor(queryClient) });

    expect(await screen.findByText("The supervisor dashboard snapshot could not be loaded.")).toBeInTheDocument();
    screen.getByRole("button", { name: /retry/i }).click();
    expect(await screen.findByRole("heading", { name: "Command Center" })).toBeInTheDocument();
    expect(calls).toBe(2);
  });

  it("redirects Support Agent role back to tickets inbox without loading supervisor dashboard", async () => {
    currentRole = "support_agent";
    let supervisorCalls = 0;
    server.use(
      http.get("http://127.0.0.1:8000/dashboard/supervisor", () => {
        supervisorCalls += 1;
        return HttpResponse.json(supervisorFixture());
      }),
    );
    const queryClient = createQueryClient();
    render(<OverviewPage />, { wrapper: wrapperFor(queryClient) });

    expect(mockReplace).toHaveBeenCalledWith("/dashboard/tickets");
    await waitFor(() => expect(supervisorCalls).toBe(0));
  });
});
