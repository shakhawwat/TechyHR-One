import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, vi } from "vitest";
import AgentWorkspacePage from "@/app/dashboard/tickets/[ticketId]/workspace/page";
import { server } from "./test-server";

const TICKET_ID = "a1b2c3d4-e5f6-7890-abcd-ef1234567890";
const routeTicketId = TICKET_ID;
let routeSearchParams = new URLSearchParams();
const currentUser: { id: string; role: string; full_name: string } | null = {
  id: "usr-admin-001",
  role: "administrator",
  full_name: "Admin User",
};
const notify = vi.fn();

vi.mock("next/navigation", () => ({
  useParams: () => ({ ticketId: routeTicketId }),
  useSearchParams: () => routeSearchParams,
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({ user: currentUser }),
}));

vi.mock("@/components/ui/toast", () => ({
  useToast: () => notify,
}));

// ---------------------------------------------------------------------------
// Shared workspace fixture
// ---------------------------------------------------------------------------

const baseWorkspace = {
  ticket: {
    id: TICKET_ID,
    created_at: "2026-07-18T10:00:00Z",
    updated_at: "2026-07-18T10:00:00Z",
    customer_id: "cust-uuid-001",
    assigned_to_id: null,
    ticket_number: "TKT-WORKSPACE001",
    subject: "Workspace integration test ticket",
    summary: null,
    status: "open",
    priority: "high",
    category: "order",
    resolved_at: null,
    closed_at: null,
    reopened_at: null,
    resolution_code: null,
    resolution_summary: null,
    closure_reason: null,
    last_status_changed_at: "2026-07-18T10:00:00Z",
  },
  customer: {
    id: "cust-uuid-001",
    full_name: "Jane Workspace",
    email: "jane.workspace@example.com",
    phone: null,
    external_customer_id: "EXT-001",
    risk_flag: false,
  },
  order: null,
  conversation: null,
  internal_notes: [] as unknown[],
  assignment: null,
  assignment_history: [],
  lifecycle: null,
  approval: null,
  latest_agent_run: null,
  ai_context: {
    intent: "refund_request",
    intent_confidence: 0.92,
    risk: "low",
    handoff_type: null,
    queue_recommendation: null,
    sla_recommendation: null,
    agent_run_status: null,
    draft_response: null,
    reason_codes: null,
    suggestions: [],
  },
  memory_context: null,
  sla: {
    sla_minutes: 240,
    due_at: "2026-07-18T14:00:00Z",
    is_warning: false,
    is_breached: false,
  },
  notifications: {
    unread_count: 0,
    latest_notifications: [],
  },
  allowed_actions: {
    can_assign: true,
    can_reassign: false,
    can_unassign: false,
    can_add_internal_note: true,
    can_edit_own_note: true,
    can_approve: false,
    can_reject: false,
    can_triage: true,
    can_start_work: false,
    can_wait_for_customer: false,
    can_wait_for_approval: false,
    can_resolve: false,
    can_close: false,
    can_reopen: false,
    can_send_response: false,
    can_interact_with_customer: true,
    send_block_reason: "Response sending is not available in workspace.",
  },
  links: {
    ticket_detail: `/dashboard/tickets/${TICKET_ID}`,
    workspace: `/dashboard/tickets/${TICKET_ID}/workspace`,
    approval_detail: null,
  },
};

function mockWorkspace(override: Partial<typeof baseWorkspace> = {}) {
  server.use(
    http.get(
      `http://127.0.0.1:8000/tickets/${TICKET_ID}/workspace`,
      () => HttpResponse.json({ ...baseWorkspace, ...override }),
    ),
    http.get("http://127.0.0.1:8000/assignments/agents", () =>
      HttpResponse.json([
        {
          id: "agent-profile-1",
          user_id: "agent-user-1",
          user_email: "agent@example.com",
          user_full_name: "Mina Rahman",
          user_role: "support_agent",
          availability_status: "available",
          is_assignable: true,
          max_active_assignments: 8,
          active_assignments: 1,
          queue_memberships: [],
        },
      ]),
    ),
    http.post(
      `http://127.0.0.1:8000/assignments/tickets/${TICKET_ID}/preview`,
      () =>
        HttpResponse.json({
          eligible_agents: [
            {
              agent_profile_id: "agent-profile-1",
              full_name: "Mina Rahman",
            },
          ],
        }),
    ),
    http.get(`http://127.0.0.1:8000/staff/tickets/${TICKET_ID}/events`, () =>
      new HttpResponse(": connected\n\n", {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      }),
    ),
    http.post(`http://127.0.0.1:8000/staff/tickets/${TICKET_ID}/presence`, () =>
      HttpResponse.json({ presence: "online" }),
    ),
  );
}

function mockWorkspaceError(status = 403) {
  server.use(
    http.get(
      `http://127.0.0.1:8000/tickets/${TICKET_ID}/workspace`,
      () => HttpResponse.json({ detail: "Forbidden" }, { status }),
    ),
    http.get("http://127.0.0.1:8000/assignments/agents", () =>
      HttpResponse.json([]),
    ),
    http.post(
      `http://127.0.0.1:8000/assignments/tickets/${TICKET_ID}/preview`,
      () => HttpResponse.json({ eligible_agents: [] }),
    ),
  );
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return {
    queryClient,
    ...render(
    <QueryClientProvider client={queryClient}>
      <AgentWorkspacePage />
    </QueryClientProvider>,
    ),
  };
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("AgentWorkspacePage", () => {
  beforeEach(() => {
    routeSearchParams = new URLSearchParams();
    currentUser.role = "administrator";
  });

  test("renders conversation-first workspace sections for a ticket", async () => {
    mockWorkspace();
    renderPage();

    await waitFor(() =>
      screen.getByText("Workspace integration test ticket"),
    );

    expect(screen.getByText("Workspace integration test ticket")).toBeTruthy();
    expect(screen.getByText("Customer")).toBeTruthy();
    expect(screen.getByText("Order")).toBeTruthy();
    expect(screen.getByText("SupGent Assist")).toBeTruthy();
    expect(screen.getByText("Internal notes")).toBeTruthy();
    expect(screen.queryByText("Verified Order")).not.toBeInTheDocument();
    expect(screen.queryByText("AI Assistance")).not.toBeInTheDocument();
    expect(screen.queryByText(TICKET_ID)).not.toBeInTheDocument();
  });

  test("loads aggregate conversation workspace when inbox passes conversation_id", async () => {
    routeSearchParams = new URLSearchParams("conversation_id=conv-aggregate-001");
    let aggregateCalls = 0;
    let legacyCalls = 0;
    server.use(
      http.get(
        "http://127.0.0.1:8000/dashboard/conversations/conv-aggregate-001/workspace",
        () => {
          aggregateCalls += 1;
          return HttpResponse.json({
            workspace: {
              ...baseWorkspace,
              conversation: {
                id: "conv-aggregate-001",
                ticket_id: TICKET_ID,
                channel: "web_chat",
                subject: "Conversation",
                messages: [],
              },
            },
            ownership: {
              type: "human",
              agent_id: "agent-profile-1",
              agent_name: "Mina Rahman",
              runtime_state: "human_working",
              changed_at: "2026-07-18T10:08:00Z",
            },
            ai: {
              available: true,
              working: false,
              current_goal: "Prepare a safe refund response.",
              summary: "Customer is asking about refund timing.",
              capabilities: {
                can_draft_response: true,
                can_request_approval: true,
                can_search_knowledge: true,
                can_take_over: true,
                can_hand_back: false,
                can_summarize: true,
              },
              latest_execution: {
                id: "exec-001",
                action_type: "draft_response",
                tool_name: "response_draft",
                status: "completed",
                safe_summary: "Draft prepared for human review.",
                approval_request_id: null,
                updated_at: "2026-07-18T10:09:00Z",
              },
              activity: [],
            },
            approvals: [
              {
                id: "33333333-3333-4333-8333-333333333333",
                ticket_id: TICKET_ID,
                type: "refund",
                customer: "Jane Workspace",
                requested_action: "Approve refund draft",
                ai_summary: "Refund is inside the allowed window.",
                risk_context: "Low risk",
                requested_at: "2026-07-18T10:09:00Z",
                can_approve: true,
                can_reject: true,
              },
            ],
          });
        },
      ),
      http.get(`http://127.0.0.1:8000/tickets/${TICKET_ID}/workspace`, () => {
        legacyCalls += 1;
        return HttpResponse.json(baseWorkspace);
      }),
      http.get("http://127.0.0.1:8000/assignments/agents", () => HttpResponse.json([])),
      http.post(`http://127.0.0.1:8000/assignments/tickets/${TICKET_ID}/preview`, () =>
        HttpResponse.json({ eligible_agents: [] }),
      ),
      http.get(`http://127.0.0.1:8000/staff/tickets/${TICKET_ID}/events`, () =>
        new HttpResponse(": connected\n\n", {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      ),
      http.post(`http://127.0.0.1:8000/staff/tickets/${TICKET_ID}/presence`, () =>
        HttpResponse.json({ presence: "online" }),
      ),
    );

    renderPage();

    expect(await screen.findByText("Mina Rahman")).toBeInTheDocument();
    expect(screen.getByText("Human handling")).toBeInTheDocument();
    expect(screen.getByText("Prepare a safe refund response.")).toBeInTheDocument();
    expect(screen.getByText("Approve refund draft")).toBeInTheDocument();
    expect(aggregateCalls).toBe(1);
    expect(legacyCalls).toBe(0);
  });

  test("support-agent workspace does not load supervisor agent directory", async () => {
    currentUser.role = "support_agent";
    let agentDirectoryCalls = 0;
    let assignmentPreviewCalls = 0;
    mockWorkspace();
    server.use(
      http.get("http://127.0.0.1:8000/assignments/agents", () => {
        agentDirectoryCalls += 1;
        return HttpResponse.json([]);
      }),
      http.post(
        `http://127.0.0.1:8000/assignments/tickets/${TICKET_ID}/preview`,
        () => {
          assignmentPreviewCalls += 1;
          return HttpResponse.json({ eligible_agents: [] });
        },
      ),
    );

    renderPage();

    await waitFor(() =>
      screen.getByText("Workspace integration test ticket"),
    );
    expect(agentDirectoryCalls).toBe(0);
    expect(assignmentPreviewCalls).toBe(0);
    currentUser.role = "administrator";
  });

  test("shows customer info", async () => {
    mockWorkspace();
    renderPage();

    await waitFor(() => screen.getByText("Jane Workspace"));
    expect(screen.getByText("jane.workspace@example.com")).toBeTruthy();
  });

  test("shows SLA indicator when sla present", async () => {
    mockWorkspace();
    renderPage();

    await waitFor(() =>
      screen.getByLabelText(/SLA status/),
    );
    expect(screen.getByText(/240 min SLA/)).toBeTruthy();
  });

  test("shows meaningful AI fields in SupGent Assist", async () => {
    mockWorkspace();
    renderPage();

    await waitFor(() => screen.getByText("SupGent Assist"));
    const intentLabel = await screen.findByText("Intent");
    expect(intentLabel).toBeTruthy();
    expect(screen.queryByText(/Confidence/)).not.toBeInTheDocument();
    expect(screen.queryByText("No specialty mapped")).not.toBeInTheDocument();
    expect(screen.queryByText("No data available")).not.toBeInTheDocument();
  });

  test("renders ranked AI suggestions and inserts only customer-safe text", async () => {
    mockWorkspace({
      conversation: {
        id: "conv-ai-suggestions",
        ticket_id: TICKET_ID,
        channel: "web_chat",
        subject: "Conversation",
        messages: [],
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      } as any,
      ai_context: {
        ...baseWorkspace.ai_context,
        suggestions: [
          {
            id: "suggestion-1",
            rank: 1,
            label: "Review customer attachment",
            customer_reply: "Thank you for attaching the file. I’m reviewing the information you provided.",
            recommended_action: "Human agent reviews the uploaded attachment before choosing a resolution.",
            evidence: "1 customer-visible attachment is available. Internal evidence stays here.",
            confidence: "0.86",
            requires_approval: false,
            recommended: true,
            provider: "deterministic",
            fallback_reason: "llm_disabled",
            attachment_notice: "Customer attachment available for human review. AI has not inspected its contents.",
          },
        ],
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      } as any,
    });
    renderPage();

    const user = userEvent.setup();
    await screen.findByText("Suggested reply");
    expect(screen.getByText("Recommended")).toBeInTheDocument();
    expect(screen.getByText(/AI has not inspected its contents/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /insert draft/i }));
    const composer = screen.getByLabelText(/send a message/i);
    expect(composer).toHaveValue("Thank you for attaching the file. I’m reviewing the information you provided.");
    expect(composer).not.toHaveValue(expect.stringContaining("Internal evidence"));
  });

  test("approval state suggests supervisor review without promising a refund", async () => {
    mockWorkspace({
      ticket: {
        ...baseWorkspace.ticket,
        status: "waiting_for_approval",
        category: "refund",
      },
      approval: {
        status: "pending",
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      } as any,
      ai_context: {
        ...baseWorkspace.ai_context,
        suggestions: [
          {
            id: "approval-required",
            rank: 1,
            label: "Explain supervisor review",
            customer_reply: "Thanks for your patience. This request needs a supervisor review before we can confirm the final resolution.",
            recommended_action: "Wait for supervisor approval before promising a refund, replacement, or account action.",
            evidence: "Current workflow state shows supervisor approval is pending.",
            confidence: "0.82",
            requires_approval: true,
            recommended: true,
            provider: "deterministic",
            fallback_reason: null,
            attachment_notice: null,
          },
        ],
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      } as any,
    });
    renderPage();

    await screen.findByText("Explain supervisor review");
    expect(screen.getByText("Approval required before final outcome")).toBeInTheDocument();
    expect(screen.getByText(/needs a supervisor review/i)).toBeInTheDocument();
    expect(screen.queryByText(/refund completed/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/refund has been approved/i)).not.toBeInTheDocument();
  });

  test("keeps permissions behind More while preserving action badges", async () => {
    mockWorkspace();
    renderPage();

    const user = userEvent.setup();
    await waitFor(() => screen.getByText("More"));
    await user.click(screen.getByText("More"));
    await user.click(screen.getByText("Available actions"));
    expect(screen.getByText("Assign")).toBeTruthy();
    expect(screen.getByText("Add note")).toBeTruthy();
  });

  test("read-only workspace does not open realtime or receipt endpoints", async () => {
    let eventCalls = 0;
    let presenceCalls = 0;
    let receiptCalls = 0;
    server.use(
      http.get(`http://127.0.0.1:8000/staff/tickets/${TICKET_ID}/events`, () => {
        eventCalls += 1;
        return new HttpResponse(null, { status: 403 });
      }),
      http.post(`http://127.0.0.1:8000/staff/tickets/${TICKET_ID}/presence`, () => {
        presenceCalls += 1;
        return HttpResponse.json({ detail: "Forbidden" }, { status: 403 });
      }),
      http.post(
        `http://127.0.0.1:8000/staff/tickets/${TICKET_ID}/messages/msg-customer-1/read`,
        () => {
          receiptCalls += 1;
          return HttpResponse.json({ detail: "Forbidden" }, { status: 403 });
        },
      ),
    );
    mockWorkspace({
      allowed_actions: {
        ...baseWorkspace.allowed_actions,
        can_interact_with_customer: false,
      },
      conversation: {
        id: "conv-001",
        ticket_id: TICKET_ID,
        channel: "web_chat",
        subject: "Conversation",
        messages: [
          {
            id: "msg-customer-1",
            conversation_id: "conv-001",
            sender_type: "customer",
            sender_user_id: "cust-user-001",
            sender_name: "Jane Workspace",
            content: "Please help with my order.",
            message_type: "text",
            visibility: "customer_visible",
            attachments: [],
            created_at: "2026-07-18T10:06:00Z",
            updated_at: "2026-07-18T10:06:00Z",
          },
        ],
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      } as any,
    });

    renderPage();

    expect(await screen.findByText("Read-only workspace")).toBeInTheDocument();
    await new Promise((resolve) => window.setTimeout(resolve, 100));
    expect(eventCalls).toBe(0);
    expect(presenceCalls).toBe(0);
    expect(receiptCalls).toBe(0);
  });

  test("reuses refreshed active draft when create returns active-draft conflict", async () => {
    const user = userEvent.setup();
    let workspaceCalls = 0;
    let createCalls = 0;
    let updateCalls = 0;
    server.use(
      http.get(`http://127.0.0.1:8000/tickets/${TICKET_ID}/workspace`, () => {
        workspaceCalls += 1;
        return HttpResponse.json({
          ...baseWorkspace,
          conversation: {
            id: "conv-draft",
            ticket_id: TICKET_ID,
            channel: "web_chat",
            subject: "Conversation",
            messages: [],
          },
          response_workflow: workspaceCalls > 1
            ? {
                ai_suggestion: null,
                ai_suggestions: [],
                active_draft: {
                  id: "draft-existing",
                  ticket_id: TICKET_ID,
                  author_user_id: currentUser.id,
                  source_agent_run_id: null,
                  approval_request_id: null,
                  original_ai_text: "Existing text",
                  current_text: "Existing text",
                  status: "draft",
                  version: 3,
                  created_at: "2026-07-18T10:00:00Z",
                  updated_at: "2026-07-18T10:00:00Z",
                  validated_at: null,
                  sent_at: null,
                  sent_message_id: null,
                },
                validation: null,
                can_create_draft: false,
                can_edit_draft: true,
                can_validate: true,
                can_send: true,
                send_block_reason: null,
              }
            : {
                ai_suggestion: null,
                ai_suggestions: [],
                active_draft: null,
                validation: null,
                can_create_draft: true,
                can_edit_draft: false,
                can_validate: false,
                can_send: true,
                send_block_reason: null,
              },
        });
      }),
      http.post(`http://127.0.0.1:8000/tickets/${TICKET_ID}/response-drafts`, () => {
        createCalls += 1;
        return HttpResponse.json(
          { detail: "An active draft already exists for this ticket." },
          { status: 422 },
        );
      }),
      http.patch(`http://127.0.0.1:8000/tickets/${TICKET_ID}/response-drafts/draft-existing`, async ({ request }) => {
        updateCalls += 1;
        expect(await request.json()).toEqual({
          current_text: "We are checking this now.",
          expected_version: 3,
        });
        return HttpResponse.json({
          id: "draft-existing",
          ticket_id: TICKET_ID,
          author_user_id: currentUser.id,
          current_text: "We are checking this now.",
          original_ai_text: "Existing text",
          status: "draft",
          version: 4,
          created_at: "2026-07-18T10:00:00Z",
          updated_at: "2026-07-18T10:01:00Z",
        });
      }),
    );

    renderPage();

    await user.type(await screen.findByLabelText(/send a message/i), "We are checking this now.");
    await user.click(screen.getByRole("button", { name: /save draft/i }));

    await waitFor(() => expect(createCalls).toBe(1));
    expect(updateCalls).toBe(1);
  });

  test("shows Add internal note button for permitted user", async () => {
    mockWorkspace();
    renderPage();

    const user = userEvent.setup();
    await waitFor(() => screen.getByText("Internal notes"));
    await user.click(screen.getByText("Internal notes"));
    const addBtn = await screen.findByRole("button", { name: /add internal note/i });
    expect(addBtn).toBeTruthy();
  });

  test("opens note composer on Add button click", async () => {
    mockWorkspace();
    renderPage();

    const user = userEvent.setup();
    await waitFor(() => screen.getByText("Internal notes"));
    await user.click(screen.getByText("Internal notes"));
    const addBtn = await screen.findByRole("button", { name: /add internal note/i });
    await user.click(addBtn);

    expect(screen.getByPlaceholderText(/Write an internal note/)).toBeTruthy();
    expect(screen.getByRole("button", { name: /add note/i })).toBeTruthy();
  });

  test("submit button is disabled when note body is empty", async () => {
    mockWorkspace();
    renderPage();

    const user = userEvent.setup();
    await waitFor(() => screen.getByText("Internal notes"));
    await user.click(screen.getByText("Internal notes"));
    const addBtn = await screen.findByRole("button", { name: /add internal note/i });
    await user.click(addBtn);

    const submitBtn = screen.getByTestId("note-composer")
      .querySelector("button[id^='note-submit-']") as HTMLButtonElement;
    expect(submitBtn?.disabled).toBe(true);
  });

  test("renders no notes empty state", async () => {
    mockWorkspace({ internal_notes: [] });
    renderPage();

    const user = userEvent.setup();
    await waitFor(() => screen.getByText("Internal notes"));
    await user.click(screen.getByText("Internal notes"));
    expect(screen.getByText("No internal notes yet.")).toBeTruthy();
  });

  test("renders existing internal notes", async () => {
    mockWorkspace({
      internal_notes: [
        {
          id: "note-001",
          ticket_id: TICKET_ID,
          author_id: "usr-admin-001",
          author_name: "Admin User",
          author_role: "administrator",
          body: "This is an existing note",
          is_edited: false,
          edited_at: null,
          created_at: "2026-07-18T10:05:00Z",
          updated_at: "2026-07-18T10:05:00Z",
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        } as any,
      ],
    });
    renderPage();

    const user = userEvent.setup();
    await waitFor(() => screen.getByText("Internal notes"));
    await user.click(screen.getByText("Internal notes"));
    await waitFor(() => screen.getByText("This is an existing note"));
    expect(screen.getByText("This is an existing note")).toBeTruthy();
    expect(screen.getByText("Admin User")).toBeTruthy();
  });

  test("shows breached SLA with danger styling", async () => {
    mockWorkspace({
      sla: {
        sla_minutes: 60,
        due_at: "2026-07-18T09:00:00Z",
        is_warning: false,
        is_breached: true,
      },
    });
    renderPage();

    await waitFor(() => screen.getByText("SLA breached"));
    expect(screen.getByText("SLA breached")).toBeTruthy();
  });

  test("shows error state when workspace API fails", async () => {
    mockWorkspaceError(500);
    renderPage();

    await waitFor(() => screen.getByText("Workspace unavailable"));
  });

  test("hides add note button when not permitted", async () => {
    mockWorkspace({
      allowed_actions: {
        ...baseWorkspace.allowed_actions,
        can_add_internal_note: false,
      },
    });
    renderPage();

    const user = userEvent.setup();
    await waitFor(() => screen.getByText("Internal notes"));
    await user.click(screen.getByText("Internal notes"));
    expect(screen.queryByRole("button", { name: /add internal note/i })).toBeNull();
  });

  test("shows back to inbox link", async () => {
    mockWorkspace();
    renderPage();

    await waitFor(() => screen.getByText("Inbox"));
    const link = screen.getByText("Inbox").closest("a");
    expect(link?.getAttribute("href")).toBe("/dashboard/tickets");
  });

  test("shows conversation section even when null", async () => {
    mockWorkspace({ conversation: null });
    renderPage();

    await waitFor(() => screen.getByText("Live Conversation"));
    expect(screen.getByText("No conversation linked to this ticket.")).toBeTruthy();
  });

  test("acknowledges each customer message receipt once across workspace refetches", async () => {
    let receiptCalls = 0;
    server.use(
      http.post(
        `http://127.0.0.1:8000/staff/tickets/${TICKET_ID}/messages/msg-customer-1/read`,
        () => {
          receiptCalls += 1;
          return HttpResponse.json({ message_id: "msg-customer-1", read_at: "2026-07-18T10:10:00Z" });
        },
      ),
    );
    mockWorkspace({
      conversation: {
        id: "conv-001",
        ticket_id: TICKET_ID,
        channel: "web_chat",
        subject: "Conversation",
        messages: [
          {
            id: "msg-customer-1",
            conversation_id: "conv-001",
            sender_type: "customer",
            sender_user_id: "cust-user-001",
            sender_name: "Jane Workspace",
            content: "Please help with my order.",
            message_type: "text",
            visibility: "customer_visible",
            attachments: [],
            created_at: "2026-07-18T10:06:00Z",
            updated_at: "2026-07-18T10:06:00Z",
          },
        ],
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      } as any,
    });

    const rendered = renderPage();
    await waitFor(() => expect(receiptCalls).toBe(1));
    await rendered.queryClient.invalidateQueries({ queryKey: ["workspace", TICKET_ID] });
    await new Promise((resolve) => window.setTimeout(resolve, 50));

    expect(receiptCalls).toBe(1);
  });
});
