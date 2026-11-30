import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi, beforeEach } from "vitest";
import ApprovalDetailPage from "@/app/dashboard/approvals/[approvalId]/page";
import { server } from "./test-server";

let currentUser: { role: string } | null = { role: "supervisor" };
const notify = vi.fn();

vi.mock("next/navigation", () => ({
  useParams: () => ({
    approvalId: "1609d6d2-57c8-494b-bab3-f99c8929ca37",
  }),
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
      <ApprovalDetailPage />
    </QueryClientProvider>,
  );
}

describe("approval detail page", () => {
  beforeEach(() => {
    currentUser = { role: "supervisor" };
    notify.mockReset();
  });

  it("normalizes legacy action types and approves the recommendation", async () => {
    const approvalPayload = {
      id: "1609d6d2-57c8-494b-bab3-f99c8929ca37",
      created_at: "2026-07-17T19:43:51Z",
      updated_at: "2026-07-17T19:43:51Z",
      agent_run_id: "c7ac283e-9940-4930-b8a5-063d068229d2",
      requested_by_id: null,
      reviewed_by_id: null,
      status: "pending",
      reason: "Manual review required",
      draft_content: "Draft approval content",
      reviewer_notes: null,
      approval_metadata: {
        action_type: "payment_issue_review",
        risk_level: "high",
        risk_reasons: ["policy_review"],
      },
      reviewed_at: null,
      expires_at: null,
    };
    let approved = false;

    server.use(
      http.get(
        "http://127.0.0.1:8000/ai/approvals/1609d6d2-57c8-494b-bab3-f99c8929ca37",
        () =>
          HttpResponse.json({
            ...approvalPayload,
            status: approved ? "approved" : "pending",
            reviewed_by_id: approved ? "reviewer-1" : null,
            reviewer_notes: approved ? "Looks good." : null,
            reviewed_at: approved ? "2026-07-17T19:45:00Z" : null,
          }),
      ),
      http.get(
        "http://127.0.0.1:8000/ai/approvals/1609d6d2-57c8-494b-bab3-f99c8929ca37/payment-issue-review",
        () =>
          HttpResponse.json({
            action_type: "payment_issue_recommendation",
            approval_status: approved ? "approved" : "pending",
          }),
      ),
      http.post(
        "http://127.0.0.1:8000/ai/approvals/1609d6d2-57c8-494b-bab3-f99c8929ca37/approve",
        async ({ request }) => {
          const body = (await request.json()) as {
            reviewer_notes?: string | null;
          };
          expect(body.reviewer_notes).toBe("Looks good.");
          approved = true;
          return HttpResponse.json({
            approval: {
              ...approvalPayload,
              status: "approved",
              reviewed_by_id: "reviewer-1",
              reviewer_notes: "Looks good.",
              reviewed_at: "2026-07-17T19:45:00Z",
            },
            agent_run: {
              id: approvalPayload.agent_run_id,
              created_at: "2026-07-17T19:43:00Z",
              updated_at: "2026-07-17T19:45:00Z",
              ticket_id: "ticket-1",
              conversation_id: "conversation-1",
              triggering_message_id: "message-1",
              status: "completed",
              workflow_name: "support_ticket_workflow",
              workflow_version: "1.0.0",
              intent: "payment_issue",
              risk_level: "high",
              confidence: null,
              draft_response: "Draft approval content",
              requires_approval: true,
              state_json: {},
              started_at: "2026-07-17T19:43:00Z",
              completed_at: "2026-07-17T19:45:00Z",
              failed_at: null,
              error_message: null,
              steps: [],
              approval_requests: [],
            },
            message_id: "message-2",
          });
        },
      ),
    );

    renderPage();
    const user = userEvent.setup();

    expect(
      await screen.findByRole("heading", {
        name: "Payment Issue Recommendation",
      }),
    ).toBeInTheDocument();
    await user.click(
      await screen.findByRole("button", {
        name: "Approve recommendation",
      }),
    );
    await user.type(screen.getByLabelText("Reviewer notes"), "Looks good.");
    await user.click(screen.getByRole("button", { name: "Confirm approval" }));

    expect(notify).toHaveBeenCalled();
  });

  it("hides decision controls from support agents", async () => {
    currentUser = { role: "support_agent" };
    let approvalCalls = 0;
    server.use(
      http.get("http://127.0.0.1:8000/ai/approvals/:approvalId", () => {
        approvalCalls += 1;
        return HttpResponse.json({ detail: "Forbidden" }, { status: 403 });
      }),
    );

    renderPage();

    expect(
      await screen.findByText("You do not have permission to view this approval."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Approve recommendation" }),
    ).not.toBeInTheDocument();
    expect(approvalCalls).toBe(0);
  });
});
