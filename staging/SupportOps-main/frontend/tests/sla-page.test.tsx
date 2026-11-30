import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import SlaPage from "@/app/dashboard/sla/page";
import { server } from "./test-server";

let currentRole = "supervisor";
const replace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({ user: { role: currentRole }, role: currentRole }),
}));

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <SlaPage />
    </QueryClientProvider>,
  );
}

function sla(overrides: Record<string, unknown> = {}) {
  return {
    cases_with_sla: 12,
    warnings: 0,
    breaches: 0,
    breach_rate: 0,
    breaches_by_queue: {},
    breaches_by_priority: {},
    active_at_risk_tickets: 0,
    average_time_overdue: null,
    average_time_remaining_at_warning: null,
    oldest_breached_ticket_age_seconds: null,
    ...overrides,
  };
}

function queueMetrics() {
  return {
    queues: [
      {
        queue_id: "queue-1",
        queue_name: "general_support",
        active_assignments: 4,
        unassigned_waiting: 2,
        eligible_agents: 3,
        available_agents: 2,
        busy_agents: 1,
        capacity_total: 20,
        capacity_used: 4,
        capacity_remaining: 16,
        average_ticket_age: null,
        sla_breach_count: 1,
        approval_backlog: null,
      },
    ],
  };
}

describe("SLA page", () => {
  beforeEach(() => {
    currentRole = "supervisor";
    replace.mockClear();
  });

  it("shows a quiet healthy state without invented SLA risks", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/analytics/sla", () => HttpResponse.json(sla())),
      http.get("http://127.0.0.1:8000/analytics/queues", () => HttpResponse.json({ queues: [] })),
    );

    renderPage();

    expect(await screen.findByText("No SLA risks right now")).toBeInTheDocument();
    expect(screen.getByText(/There are currently no SLA warnings or breaches requiring attention/i)).toBeInTheDocument();
    expect(screen.queryByText(/backend|frontend|OpenAPI|contract unavailable|calculating timers/i)).not.toBeInTheDocument();
  });

  it("shows warnings, breaches, queue pressure, and ticket-filter links", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/analytics/sla", () =>
        HttpResponse.json(sla({
          warnings: 2,
          breaches: 1,
          breach_rate: 0.08,
          active_at_risk_tickets: 3,
          breaches_by_queue: { general_support: 1 },
          average_time_overdue: 3600,
          average_time_remaining_at_warning: 900,
          oldest_breached_ticket_age_seconds: 7200,
        })),
      ),
      http.get("http://127.0.0.1:8000/analytics/queues", () => HttpResponse.json(queueMetrics())),
    );

    renderPage();

    expect(await screen.findByText("Intervention queue")).toBeInTheDocument();
    expect(screen.getByText("Active conversations needing SLA attention")).toBeInTheDocument();
    expect(screen.getByText("SLA warnings requiring attention")).toBeInTheDocument();
    expect(screen.getByText("SLA breaches")).toBeInTheDocument();
    expect(screen.getByText("Current SLA breach rate")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getAllByText("2").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("8.0%")).toBeInTheDocument();
    expect(screen.getByText("1 breached")).toBeInTheDocument();
    expect(screen.getByText("General Support")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View SLA-risk tickets" })).toHaveAttribute("href", "/dashboard/tickets?sla_risk=true");
    expect(screen.getAllByRole("link", { name: "View tickets" })[0]).toHaveAttribute("href", "/dashboard/tickets?queue_id=queue-1&sla_risk=true");
    expect(screen.queryByText(/analytics API|deadline ordering|OpenAPI/i)).not.toBeInTheDocument();
  });

  it("keeps support agents out of SLA operations", async () => {
    currentRole = "support_agent";
    renderPage();
    expect(await screen.findByText("SLA operations require a Supervisor or Administrator role.")).toBeInTheDocument();
    expect(replace).toHaveBeenCalledWith("/dashboard/tickets?notice=sla_access_restricted");
  });
});
