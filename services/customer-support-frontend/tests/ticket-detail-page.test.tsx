import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import TicketDetailPage from "@/app/dashboard/tickets/[ticketId]/page";
import { server } from "./test-server";

let routeTicketId = "TKT-E96C35261E";
let currentUser: { role: string; full_name?: string } | null = null;
const notify = vi.fn();

vi.mock("next/navigation", () => ({
  useParams: () => ({ ticketId: routeTicketId }),
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({ user: currentUser }),
}));

vi.mock("@/components/ui/toast", () => ({
  useToast: () => notify,
}));

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <TicketDetailPage />
    </QueryClientProvider>,
  );
}

const ticketId = "9ad3d463-f80d-400f-8559-446e7b281652";
const approvalId = "1609d6d2-57c8-494b-bab3-f99c8929ca37";

function mockTicketDetail({ timelineStatus = 200, approvalStatus = 200 } = {}) {
  server.use(
    http.get(`http://127.0.0.1:8000/tickets/by-number/TKT-E96C35261E`, () =>
      HttpResponse.json({
        id: ticketId,
        created_at: "2026-07-17T19:43:50Z",
        updated_at: "2026-07-17T19:43:50Z",
        customer_id: "5f76fdf4-57fc-4436-aac8-845697da2e05",
        assigned_to_id: null,
        ticket_number: "TKT-E96C35261E",
        subject: "Please refund this order",
        summary: null,
        status: "waiting_for_approval",
        priority: "normal",
        category: "refund",
        resolved_at: null,
        closed_at: null,
        reopened_at: null,
        resolution_code: null,
        resolution_summary: null,
        closure_reason: null,
        last_status_changed_at: "2026-07-17T19:43:50Z",
      }),
    ),
    http.get(`http://127.0.0.1:8000/traces/tickets/${ticketId}`, () => {
      if (timelineStatus !== 200) return HttpResponse.json({ detail: "Broken" }, { status: timelineStatus });
      return HttpResponse.json({
        ticket_id: ticketId,
        limit: 100,
        offset: 0,
        total: 2,
        events: [
          {
            event_id: ticketId,
            event_type: "ticket_created",
            source_type: "ticket",
            source_id: ticketId,
            timestamp: "2026-07-17T19:43:50Z",
            sequence: 1,
            status: "waiting_for_approval",
            title: "Ticket created",
            summary: "Please refund this order",
            duration_ms: null,
            reason_codes: [],
            confidence: null,
            input_references: [],
            output_json: {},
            error_code: null,
            error_message: null,
            metadata_json: {},
          },
          {
            event_id: approvalId,
            event_type: "approval_pending",
            source_type: "approval_request",
            source_id: approvalId,
            timestamp: "2026-07-17T19:43:51Z",
            sequence: 2,
            status: "pending",
            title: "Approval request",
            summary: "Approval request status changed.",
            duration_ms: null,
            reason_codes: [],
            confidence: null,
            input_references: [],
            output_json: {},
            error_code: null,
            error_message: null,
            metadata_json: {},
          },
        ],
      });
    }),
    http.get(`http://127.0.0.1:8000/memory/tickets/${ticketId}/context`, () =>
      HttpResponse.json({
        customer_id: "5f76fdf4-57fc-4436-aac8-845697da2e05",
        ticket_id: ticketId,
        current_ticket: { status: "waiting_for_approval" },
        current_summary: {
          id: "592761ac-cbe8-4353-a8fe-ec3629bbda28",
          summary_text: "Ticket status: open.",
          created_at: "2026-07-17T19:43:50Z",
        },
        lifecycle_state: "waiting_for_approval",
        assignment_state: null,
        approval_state: { status: "pending", approval_request_id: approvalId },
        related_tickets: [],
        unresolved_cases: [],
        recent_resolutions: [],
        memories: [],
        recurring_issue_indicators: [],
        evidence_references: [],
        verified_order_context: [],
        warnings: [],
        generated_at: "2026-07-17T19:44:00Z",
        freshness: {
          summary_current: false,
          summary_stale_reason: "summary_generated_before_latest_ticket_update",
          memory_expired_count: 0,
        },
      }),
    ),
    http.get(`http://127.0.0.1:8000/ai/approvals/${approvalId}`, () => {
      if (approvalStatus !== 200) return HttpResponse.json({ detail: "Nope" }, { status: approvalStatus });
      return HttpResponse.json({
        id: approvalId,
        created_at: "2026-07-17T19:43:51Z",
        updated_at: "2026-07-17T19:43:51Z",
        agent_run_id: "c7ac283e-9940-4930-b8a5-063d068229d2",
        requested_by_id: null,
        reviewed_by_id: null,
        status: "pending",
        reason: "Review required",
        draft_content: "Draft",
        reviewer_notes: null,
        approval_metadata: { action_type: "refund_recommendation" },
        reviewed_at: null,
        expires_at: null,
      });
    }),
    http.get(`http://127.0.0.1:8000/assignments/tickets/${ticketId}`, () =>
      HttpResponse.json({ detail: "Not found" }, { status: 404 }),
    ),
    http.get(`http://127.0.0.1:8000/assignments/tickets/${ticketId}/history`, () =>
      HttpResponse.json([]),
    ),
  );
}

describe("ticket detail page", () => {
  beforeEach(() => {
    routeTicketId = "TKT-E96C35261E";
    currentUser = null;
    notify.mockReset();
  });

  it("uses ticket UUID for timeline, approval UUID for approval detail, and shows stale summary warning", async () => {
    mockTicketDetail();

    renderPage();

    expect(await screen.findByText("Please refund this order")).toBeInTheDocument();
    expect(screen.getAllByText("waiting for approval").length).toBeGreaterThan(0);
    expect(await screen.findByText("2 events")).toBeInTheDocument();
    expect(screen.getByText("Approval request")).toBeInTheDocument();
    expect(screen.getAllByText("Unassigned").length).toBeGreaterThan(0);
    expect(screen.getByText("Summary generated before the latest ticket update.")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Open approval detail" })).toHaveAttribute("href", `/dashboard/approvals/${approvalId}`);
  });

  it("does not render zero events when the timeline request fails", async () => {
    mockTicketDetail({ timelineStatus: 500 });

    renderPage();

    expect(await screen.findByText("Timeline unavailable")).toBeInTheDocument();
    expect(screen.queryByText("0 events")).not.toBeInTheDocument();
  });

  it("distinguishes approval 403 from not found", async () => {
    mockTicketDetail({ approvalStatus: 403 });

    renderPage();

    expect(await screen.findByText("You do not have permission to view this approval.")).toBeInTheDocument();
  });

  it("shows assignment controls for supervisors and submits a manual assignment", async () => {
    currentUser = { role: "supervisor", full_name: "Supervisor Mina" };
    const user = userEvent.setup();
    let assigned = false;
    let manualAssignCalled = false;

    server.use(
      http.get(`http://127.0.0.1:8000/assignments/tickets/${ticketId}`, () =>
        assigned
          ? HttpResponse.json({
              id: "7122d230-c8ae-4987-a2f9-e7a6ad7f8d33",
              created_at: "2026-07-17T19:44:05Z",
              updated_at: "2026-07-17T19:44:05Z",
              ticket_id: ticketId,
              queue_id: "77777777-7777-4777-8777-777777777777",
              queue_name: "Refund Review",
              agent_profile_id: "88888888-8888-4888-8888-888888888888",
              agent_user_id: "99999999-9999-4999-8999-999999999999",
              agent_full_name: "Agent Noor",
              assigned_by_user_id: "aaaaaaa1-aaaa-4aaa-8aaa-aaaaaaaaaaa1",
              assignment_source: "manual",
              assignment_reason: "Supervisor routing",
              status: "active",
              assigned_at: "2026-07-17T19:44:05Z",
              unassigned_at: null,
              created: true,
            })
          : HttpResponse.json({ detail: "Not found" }, { status: 404 }),
      ),
      http.get("http://127.0.0.1:8000/assignments/queues", () =>
        HttpResponse.json([
          {
            id: "77777777-7777-4777-8777-777777777777",
            created_at: "2026-07-17T19:40:00Z",
            updated_at: "2026-07-17T19:40:00Z",
            name: "refund_review",
            display_name: "Refund Review",
            description: "Refund approvals",
            is_active: true,
            requires_supervisor: true,
            max_active_assignments_per_agent: 5,
          },
        ]),
      ),
      http.post(`http://127.0.0.1:8000/assignments/tickets/${ticketId}/preview`, () =>
        HttpResponse.json({
          ticket_id: ticketId,
          recommended_queue: "refund_review",
          selected_queue: {
            id: "77777777-7777-4777-8777-777777777777",
            created_at: "2026-07-17T19:40:00Z",
            updated_at: "2026-07-17T19:40:00Z",
            name: "refund_review",
            display_name: "Refund Review",
            description: "Refund approvals",
            is_active: true,
            requires_supervisor: true,
            max_active_assignments_per_agent: 5,
          },
          eligible_agents: [
            {
              agent_profile_id: "88888888-8888-4888-8888-888888888888",
              agent_user_id: "99999999-9999-4999-8999-999999999999",
              agent_full_name: "Agent Noor",
              user_role: "support_agent",
              skill_level: "senior",
              active_workload: 1,
              capacity: 5,
              remaining_capacity: 4,
            },
          ],
          selected_agent: {
            agent_profile_id: "88888888-8888-4888-8888-888888888888",
            agent_user_id: "99999999-9999-4999-8999-999999999999",
            agent_full_name: "Agent Noor",
            user_role: "support_agent",
            skill_level: "senior",
            active_workload: 1,
            capacity: 5,
            remaining_capacity: 4,
          },
          current_workload: 1,
          capacity: 5,
          selection_reason: "Recommended queue matches escalation policy.",
          warnings: [],
        }),
      ),
      http.get("http://127.0.0.1:8000/assignments/queues/77777777-7777-4777-8777-777777777777/workload", () =>
        HttpResponse.json({
          queue: {
            id: "77777777-7777-4777-8777-777777777777",
            created_at: "2026-07-17T19:40:00Z",
            updated_at: "2026-07-17T19:40:00Z",
            name: "refund_review",
            display_name: "Refund Review",
            description: "Refund approvals",
            is_active: true,
            requires_supervisor: true,
            max_active_assignments_per_agent: 5,
          },
          active_assignment_count: 1,
          unassigned_waiting_count: 0,
          available_agent_count: 1,
          busy_agent_count: 0,
          capacity_total: 5,
          capacity_used: 1,
          capacity_remaining: 4,
        }),
      ),
      http.get("http://127.0.0.1:8000/assignments/agents", () =>
        HttpResponse.json([
          {
            id: "88888888-8888-4888-8888-888888888888",
            user_id: "99999999-9999-4999-8999-999999999999",
            user_email: "agent.noor@example.com",
            user_full_name: "Agent Noor",
            user_role: "support_agent",
            availability_status: "available",
            is_assignable: true,
            max_active_assignments: 5,
            active_assignments: 1,
            queue_memberships: [],
          },
        ]),
      ),
      http.get("http://127.0.0.1:8000/assignments/agents/88888888-8888-4888-8888-888888888888/workload", () =>
        HttpResponse.json({
          agent: {
            id: "88888888-8888-4888-8888-888888888888",
            created_at: "2026-07-17T19:40:00Z",
            updated_at: "2026-07-17T19:40:00Z",
            user_id: "99999999-9999-4999-8999-999999999999",
            user_full_name: "Agent Noor",
            user_role: "support_agent",
            user_is_active: true,
            availability_status: "available",
            is_assignable: true,
            max_active_assignments: 5,
            current_shift_started_at: null,
            active_workload: 1,
            queue_memberships: [],
          },
          active_assignments: 1,
          capacity: 5,
          remaining_capacity: 4,
          availability: "available",
          queue_memberships: [],
          oldest_assigned_ticket_age_seconds: null,
        }),
      ),
      http.post(`http://127.0.0.1:8000/assignments/tickets/${ticketId}/manual-assign`, async ({ request }) => {
        const body = (await request.json()) as {
          queue_id: string;
          agent_profile_id: string;
        };
        expect(body.queue_id).toBe("77777777-7777-4777-8777-777777777777");
        expect(body.agent_profile_id).toBe("88888888-8888-4888-8888-888888888888");
        manualAssignCalled = true;
        assigned = true;
        return HttpResponse.json({
          id: "7122d230-c8ae-4987-a2f9-e7a6ad7f8d33",
          created_at: "2026-07-17T19:44:05Z",
          updated_at: "2026-07-17T19:44:05Z",
          ticket_id: ticketId,
          queue_id: body.queue_id,
          queue_name: "Refund Review",
          agent_profile_id: body.agent_profile_id,
          agent_user_id: "99999999-9999-4999-8999-999999999999",
          agent_full_name: "Agent Noor",
          assigned_by_user_id: "aaaaaaa1-aaaa-4aaa-8aaa-aaaaaaaaaaa1",
          assignment_source: "manual",
          assignment_reason: "Supervisor routing",
          status: "active",
          assigned_at: "2026-07-17T19:44:05Z",
          unassigned_at: null,
          created: true,
        });
      }),
    );

    mockTicketDetail();
    renderPage();

    await screen.findByText("Please refund this order");
    await user.click(await screen.findByRole("button", { name: "Assign" }));
    expect(await screen.findByText("Assign ticket")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirm assignment" }));
    expect(manualAssignCalled).toBe(true);
    expect(notify).toHaveBeenCalled();
  });
});
