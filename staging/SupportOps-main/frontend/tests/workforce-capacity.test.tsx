import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { PropsWithChildren } from "react";
import WorkforceCapacityPage from "@/app/dashboard/workforce/page";
import {
  buildSpecialtyCapacity,
  buildWorkforceSummary,
  filterAgents,
  normalizeAgent,
} from "@/lib/workforce/capacity";
import type { QueueWorkload, SupportAgentProfile } from "@/types/domain";
import { server } from "./test-server";

const replace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({
    user: { role: "supervisor" },
    status: "authenticated",
    token: "staff-token",
  }),
}));

const agents: SupportAgentProfile[] = [
  {
    id: "agent-profile-mina",
    user_id: "user-mina",
    user_full_name: "Mina Rahman",
    user_role: "support_agent",
    user_is_active: true,
    availability_status: "available",
    is_assignable: true,
    max_active_assignments: 8,
    current_shift_started_at: "2026-07-25T08:00:00Z",
    active_workload: 2,
    created_at: "2026-07-25T08:00:00Z",
    updated_at: "2026-07-25T08:00:00Z",
    queue_memberships: [
      membership("m1", "shipping", "shipping_support", "primary", "expert", "agent-profile-mina"),
      membership("m2", "returns", "returns_team", "secondary", "senior", "agent-profile-mina"),
      membership("m3", "general", "general_support", "fallback", "standard", "agent-profile-mina"),
    ],
  },
  {
    id: "agent-profile-omar",
    user_id: "user-omar",
    user_full_name: "Omar Khan",
    user_role: "support_agent",
    user_is_active: true,
    availability_status: "available",
    is_assignable: true,
    max_active_assignments: 4,
    current_shift_started_at: "2026-07-25T08:00:00Z",
    active_workload: 4,
    created_at: "2026-07-25T08:00:00Z",
    updated_at: "2026-07-25T08:00:00Z",
    queue_memberships: [membership("m4", "payment", "payment_risk", "primary", "senior", "agent-profile-omar")],
  },
  {
    id: "agent-profile-lina",
    user_id: "user-lina",
    user_full_name: "Lina Das",
    user_role: "support_agent",
    user_is_active: true,
    availability_status: "available",
    is_assignable: true,
    max_active_assignments: 5,
    current_shift_started_at: null,
    active_workload: 1,
    created_at: "2026-07-25T08:00:00Z",
    updated_at: "2026-07-25T08:00:00Z",
    queue_memberships: [membership("m5", "shipping", "shipping_support", "secondary", "standard", "agent-profile-lina")],
  },
  {
    id: "agent-profile-zero",
    user_id: "user-zero",
    user_full_name: "Zero Capacity",
    user_role: "support_agent",
    user_is_active: true,
    availability_status: "available",
    is_assignable: true,
    max_active_assignments: 0,
    current_shift_started_at: "2026-07-25T08:00:00Z",
    active_workload: 0,
    created_at: "2026-07-25T08:00:00Z",
    updated_at: "2026-07-25T08:00:00Z",
    queue_memberships: [],
  },
  {
    id: "agent-profile-over",
    user_id: "user-over",
    user_full_name: "Over Loaded",
    user_role: "support_agent",
    user_is_active: true,
    availability_status: "available",
    is_assignable: true,
    max_active_assignments: 2,
    current_shift_started_at: "2026-07-25T08:00:00Z",
    active_workload: 5,
    created_at: "2026-07-25T08:00:00Z",
    updated_at: "2026-07-25T08:00:00Z",
    queue_memberships: [],
  },
];

const queues: QueueWorkload[] = [
  {
    queue_id: "shipping",
    queue_name: "shipping_support",
    active_assignments: 3,
    unassigned_waiting: 5,
    available_agents: null,
    busy_agents: null,
    capacity_total: 10,
    capacity_used: 3,
    capacity_remaining: 7,
    average_ticket_age: null,
    sla_breach_count: 0,
  },
  {
    queue_id: "payment",
    queue_name: "payment_risk",
    active_assignments: 4,
    unassigned_waiting: null,
    available_agents: null,
    busy_agents: null,
    capacity_total: 4,
    capacity_used: 4,
    capacity_remaining: 0,
    average_ticket_age: null,
    sla_breach_count: 0,
  },
];

function membership(id: string, queue_id: string, queue_name: string, responsibility_type: string, skill_level: string, agent_profile_id: string) {
  return {
    id,
    agent_profile_id,
    queue_id,
    queue_name,
    responsibility_type,
    skill_level,
    is_active: true,
    created_at: "2026-07-25T08:00:00Z",
    updated_at: "2026-07-25T08:00:00Z",
  };
}

function wrapper() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return function Wrapper({ children }: PropsWithChildren) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  };
}

function mockWorkforceApi({ failAgentsOnce = false } = {}) {
  let agentCalls = 0;
  server.use(
    http.get("http://127.0.0.1:8000/assignments/agents", () => {
      agentCalls += 1;
      if (failAgentsOnce && agentCalls === 1) {
        return HttpResponse.json({ detail: "temporary failure" }, { status: 500 });
      }
      return HttpResponse.json(agents);
    }),
  );
  return () => agentCalls;
}

describe("workforce capacity calculations", () => {
  it("renders top-level capacity metrics from real fields", () => {
    const specialties = buildSpecialtyCapacity(queues, agents);
    const summary = buildWorkforceSummary(agents, specialties);
    expect(summary.totalAgents).toBe(5);
    expect(summary.activeConversations).toBe(12);
    expect(summary.totalCapacity).toBe(19);
  });

  it("calculates remaining capacity safely", () => {
    const mina = normalizeAgent(agents[0]);
    expect(mina.remaining).toBe(6);
    expect(mina.utilization).toBe(25);
  });

  it("does not divide by zero for zero capacity", () => {
    const zero = normalizeAgent(agents[3]);
    expect(zero.utilization).toBeNull();
    expect(zero.health).toBe("unavailable");
  });

  it("renders over-capacity state safely", () => {
    const over = normalizeAgent(agents[4]);
    expect(over.remaining).toBe(0);
    expect(over.health).toBe("review");
    expect(over.needsReview).toBe(true);
  });

  it("excludes unavailable and off-shift agents from available-now and assignable capacity", () => {
    const specialties = buildSpecialtyCapacity(queues, agents);
    const summary = buildWorkforceSummary(agents, specialties);
    expect(summary.availableNow).toBe(1);
    expect(summary.assignableCapacity).toBe(6);
  });

  it("keeps primary, secondary, and fallback responsibilities distinct", () => {
    const mina = normalizeAgent(agents[0]);
    expect(mina.primary).toHaveLength(1);
    expect(mina.secondary).toHaveLength(1);
    expect(mina.fallback).toHaveLength(1);
  });

  it("builds specialty cards without false zeroes for unavailable waiting data", () => {
    const specialty = buildSpecialtyCapacity(queues, agents).find((item) => item.name === "payment_risk");
    expect(specialty?.waitingConversations).toBeNull();
    expect(specialty?.restrictedSkillQueue).toBe(true);
    expect(specialty?.qualifiedAgents).toBe(1);
    expect(specialty?.availableQualifiedAgents).toBe(0);
  });

  it("filters by search, capacity health, responsibility, and skill level", () => {
    const normalized = agents.map(normalizeAgent);
    expect(filterAgents(normalized, { search: "shipping", availability: "all", shift: "all", primarySpecialty: "all", responsibilityType: "all", capacityHealth: "all", skillLevel: "all" })).toHaveLength(2);
    expect(filterAgents(normalized, { search: "", availability: "all", shift: "all", primarySpecialty: "all", responsibilityType: "primary", capacityHealth: "all", skillLevel: "expert" })).toHaveLength(1);
    expect(filterAgents(normalized, { search: "", availability: "all", shift: "all", primarySpecialty: "all", responsibilityType: "all", capacityHealth: "review", skillLevel: "all" })).toHaveLength(1);
  });
});

describe("workforce capacity page", () => {
  it("renders metrics, cards, filters, drawer, and hides raw ids from normal views", async () => {
    mockWorkforceApi();
    render(<WorkforceCapacityPage />, { wrapper: wrapper() });

    expect(await screen.findByRole("heading", { name: "Workforce" })).toBeInTheDocument();
    expect(await screen.findByText("Available agents")).toBeInTheDocument();
    expect(screen.getByText("Active assignments")).toBeInTheDocument();
    expect(screen.getByText("Capacity remaining")).toBeInTheDocument();
    expect(screen.getAllByText("Mina Rahman").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Shipping Support/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Payment Risk/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Not assignable").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Open Employees" })).toBeInTheDocument();
    expect(screen.queryByText("agent-profile-mina")).not.toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Name, role, or queue"), { target: { value: "Omar" } });
    expect(screen.getAllByText("Omar Khan").length).toBeGreaterThan(0);
    expect(screen.queryByText("Mina Rahman")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /View Omar Khan workforce detail/ }));
    expect(screen.getByRole("dialog", { name: /Omar Khan workforce detail/ })).toBeInTheDocument();
    expect(screen.getByText("Queue coverage")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("shows empty state when no agents are configured", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/assignments/agents", () => HttpResponse.json([])),
    );
    render(<WorkforceCapacityPage />, { wrapper: wrapper() });
    expect(await screen.findByText("No active support agents yet.")).toBeInTheDocument();
  });

  it("shows API failure and retry performs one deliberate request", async () => {
    const getCalls = mockWorkforceApi({ failAgentsOnce: true });
    render(<WorkforceCapacityPage />, { wrapper: wrapper() });
    expect(await screen.findByText("Workforce capacity data could not be loaded.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));
    await waitFor(() => expect(screen.getAllByText("Mina Rahman").length).toBeGreaterThan(0));
    expect(getCalls()).toBe(2);
  });
});
