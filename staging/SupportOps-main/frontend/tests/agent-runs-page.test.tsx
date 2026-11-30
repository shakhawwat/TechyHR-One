import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import AgentRunsPage from "@/app/dashboard/agent-runs/page";
import { server } from "./test-server";

const replace = vi.fn();
let params = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  useSearchParams: () => params,
}));

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AgentRunsPage />
    </QueryClientProvider>,
  );
}

describe("agent runs page", () => {
  beforeEach(() => {
    replace.mockReset();
    params = new URLSearchParams();
    server.use(
      http.get("http://127.0.0.1:8000/analytics/ai-operations", () =>
        HttpResponse.json({
          ai_handling_now: 3,
          human_handling_now: 1,
          waiting_approval: 1,
          handoff_pending: 0,
          policy_blocked: 1,
          execution_failures: 0,
          human_handoffs: 2,
          handoff_rate: 0.2,
          sla_risks: 0,
          autonomous_resolution_rate: 0.4,
          autonomous_resolutions: 4,
          period: {
            start_at: "2026-07-17T00:00:00Z",
            end_at: "2026-07-18T00:00:00Z",
          },
        }),
      ),
      http.get("http://127.0.0.1:8000/ai/activity", () =>
        HttpResponse.json({
          items: [
            {
              event: "execution_completed",
              label: "Refund recommendation completed",
              status: "completed",
              occurred_at: "2026-07-17T10:00:02Z",
              execution_id: "550e8400-e29b-41d4-a716-446655440000",
              ticket_id: "661f9511-f30c-52e5-b827-557766551111",
              conversation_id: null,
            },
          ],
          limit: 5,
          total: 1,
        }),
      ),
      http.get("http://127.0.0.1:8000/ai/executions", () =>
        HttpResponse.json({
          items: [
            {
              id: "550e8400-e29b-41d4-a716-446655440000",
              created_at: "2026-07-17T10:00:00Z",
              updated_at: "2026-07-17T10:00:00Z",
              ticket_id: "661f9511-f30c-52e5-b827-557766551111",
              conversation_id: "771f9511-f30c-52e5-b827-557766552222",
              agent_run_id: "881f9511-f30c-52e5-b827-557766553333",
              agent_step_id: null,
              approval_request_id: "991f9511-f30c-52e5-b827-557766554444",
              action_type: "refund_recommendation",
              tool_name: "refund_tool",
              status: "waiting_approval",
              requires_approval: true,
              handoff_required: false,
              handoff_reason: null,
              started_at: "2026-07-17T10:00:00Z",
              completed_at: null,
              safe_summary: "Refund recommendation is waiting for supervisor approval.",
              attempt_count: 1,
              idempotency_key: "refund-1",
              last_error_code: null,
              last_error_message_safe: null,
              tenant_id: "771f9511-f30c-52e5-b827-557766552222",
            },
          ],
          page: 1,
          page_size: 25,
          total: 1,
          total_pages: 1,
        }),
      ),
    );
  });

  it("links run rows by agent-run UUID and tickets by ticket UUID", async () => {
    renderPage();

    expect(await screen.findByText("Refund Recommendation")).toBeInTheDocument();
    expect(screen.getByText("Refund recommendation is waiting for supervisor approval.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open operation" })).toHaveAttribute(
      "href",
      "/dashboard/agent-runs/550e8400-e29b-41d4-a716-446655440000",
    );
    expect(screen.getByRole("link", { name: "Ticket-linked workflow" })).toHaveAttribute(
      "href",
      "/dashboard/tickets/661f9511-f30c-52e5-b827-557766551111",
    );
    expect(screen.getByRole("link", { name: "Open approval" })).toHaveAttribute(
      "href",
      "/dashboard/approvals/991f9511-f30c-52e5-b827-557766554444",
    );
  });

  it("rejects ticket numbers in direct agent-run UUID lookup", async () => {
    const user = userEvent.setup();
    renderPage();

    await screen.findByText("Refund Recommendation");
    await user.type(screen.getByLabelText("Open operation by ID"), "T-10001");
    await user.click(screen.getByRole("button", { name: /open record/i }));

    expect(screen.getByText("Enter a valid operation ID.")).toBeInTheDocument();
  });
});
