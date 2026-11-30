import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import QueuesPage from "@/app/dashboard/queues/page";
import { server } from "./test-server";

let currentRole = "administrator";
const replace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({ user: { role: currentRole }, role: currentRole, status: "authenticated", token: "staff-token" }),
}));

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <QueuesPage />
    </QueryClientProvider>,
  );
}

function queue(overrides: Record<string, unknown> = {}) {
  return {
    id: "queue-1",
    name: "general_support",
    display_name: "General Support",
    description: "Default support queue",
    is_active: true,
    requires_supervisor: false,
    ai_handling_mode: "ai_allowed",
    max_active_assignments_per_agent: 10,
    created_at: "2026-08-22T00:00:00Z",
    updated_at: "2026-08-22T00:00:00Z",
    ...overrides,
  };
}

function workload(id = "queue-1") {
  return {
    queue: queue({ id }),
    active_assignment_count: 3,
    unassigned_waiting_count: 2,
    available_agent_count: 1,
    busy_agent_count: 1,
    capacity_total: 10,
    capacity_used: 3,
    capacity_remaining: 7,
  };
}

function agent() {
  return {
    id: "agent-1",
    user_id: "user-1",
    user_full_name: "Sarah Khan",
    user_role: "support_agent",
    user_is_active: true,
    availability_status: "available",
    is_assignable: true,
    max_active_assignments: 10,
    current_shift_started_at: "2026-08-22T00:00:00Z",
    active_workload: 3,
    created_at: "2026-08-22T00:00:00Z",
    updated_at: "2026-08-22T00:00:00Z",
    queue_memberships: [
      {
        id: "membership-1",
        agent_profile_id: "agent-1",
        queue_id: "queue-1",
        queue_name: "General Support",
        responsibility_type: "primary",
        skill_level: "senior",
        is_active: true,
        created_at: "2026-08-22T00:00:00Z",
        updated_at: "2026-08-22T00:00:00Z",
      },
    ],
  };
}

describe("queues page", () => {
  beforeEach(() => {
    currentRole = "administrator";
    replace.mockClear();
  });

  it("renders queue workload, AI handling mode, capacity, and members", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/assignments/queues", () => HttpResponse.json([queue(), queue({ id: "queue-2", name: "vip_support", display_name: "VIP Support", ai_handling_mode: "human_only", requires_supervisor: true })])),
      http.get("http://127.0.0.1:8000/assignments/queues/queue-1/workload", () => HttpResponse.json(workload("queue-1"))),
      http.get("http://127.0.0.1:8000/assignments/queues/queue-2/workload", () => HttpResponse.json({ ...workload("queue-2"), queue: queue({ id: "queue-2", name: "vip_support", display_name: "VIP Support", ai_handling_mode: "human_only" }), active_assignment_count: 1, unassigned_waiting_count: 0 })),
      http.get("http://127.0.0.1:8000/assignments/agents", () => HttpResponse.json([agent()])),
    );

    renderPage();

    expect(await screen.findByText("General Support")).toBeInTheDocument();
    expect(screen.getAllByText("AI + Human").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Human only").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Sarah Khan").length).toBeGreaterThan(0);
    expect(screen.getAllByText("3 / 10").length).toBeGreaterThan(0);
    expect(screen.getByText("Supervisor required")).toBeInTheDocument();
  });

  it("allows administrators to update queue AI mode and create queues", async () => {
    const user = userEvent.setup();
    let mode: "ai_allowed" | "human_only" = "ai_allowed";
    let updated = false;
    let created = false;
    server.use(
      http.get("http://127.0.0.1:8000/assignments/queues", () => HttpResponse.json([queue({ ai_handling_mode: mode })])),
      http.get("http://127.0.0.1:8000/assignments/queues/queue-1/workload", () => HttpResponse.json(workload())),
      http.get("http://127.0.0.1:8000/assignments/agents", () => HttpResponse.json([agent()])),
      http.patch("http://127.0.0.1:8000/assignments/queues/queue-1", async ({ request }) => {
        updated = true;
        const body = await request.json() as Record<string, unknown>;
        mode = body.ai_handling_mode as "human_only";
        return HttpResponse.json(queue({ ai_handling_mode: mode }));
      }),
      http.post("http://127.0.0.1:8000/assignments/queues", async ({ request }) => {
        created = true;
        const body = await request.json() as Record<string, unknown>;
        expect(body.name).toBe("returns_team");
        return HttpResponse.json(queue({ id: "queue-created", name: "returns_team", display_name: "Returns Team" }), { status: 201 });
      }),
    );

    renderPage();

    await user.selectOptions(await screen.findByLabelText("AI handling for General Support"), "human_only");
    await waitFor(() => expect(updated).toBe(true));
    await user.type(screen.getByLabelText("Name"), "returns_team");
    await user.type(screen.getByLabelText("Display name"), "Returns Team");
    await user.click(screen.getByRole("button", { name: "Create queue" }));
    await waitFor(() => expect(created).toBe(true));
  });

  it("keeps support agents out of queue operations", async () => {
    currentRole = "support_agent";
    renderPage();
    expect(await screen.findByText("Queue operations require a Supervisor or Administrator role.")).toBeInTheDocument();
    expect(replace).toHaveBeenCalledWith("/dashboard/tickets?notice=queue_access_restricted");
  });
});
