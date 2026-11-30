import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import ApprovalsPage from "@/app/dashboard/approvals/page";
import { server } from "./test-server";

const replace = vi.fn();
let params = new URLSearchParams();
let currentUser: { id: string; role: string; full_name: string } | null = {
  id: "supervisor-1",
  role: "supervisor",
  full_name: "Supervisor User",
};

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  useSearchParams: () => params,
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({
    user: currentUser,
    loading: false,
    status: currentUser ? "authenticated" : "unauthenticated",
    token: currentUser ? "staff-token" : null,
  }),
}));

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ApprovalsPage />
    </QueryClientProvider>,
  );
}

const approvalRow = {
  id: "11111111-1111-4111-8111-111111111111",
  created_at: "2026-07-17T10:00:00Z",
  updated_at: "2026-07-17T10:00:00Z",
  ticket_id: "22222222-2222-4222-8222-222222222222",
  ticket_number: "TICK-1001",
  ticket_subject: "Refund request",
  customer_id: "33333333-3333-4333-8333-333333333333",
  customer_name: "Mina Customer",
  agent_run_id: "44444444-4444-4444-8444-444444444444",
  action_type: "legacy_manual_review",
  status: "pending",
  risk_level: "high",
  queue_id: null,
  queue_name: "Refunds",
  requested_by_user_id: null,
  requested_by_name: null,
  reviewed_by_user_id: null,
  reviewed_by_name: null,
  reviewed_at: null,
  age_seconds: 120,
  review_duration_seconds: null,
  recommendation_summary: "Refund recommendation requires approval.",
  reason_codes: ["policy_review"],
  has_evidence: true,
};

function mockApprovals(status = 200) {
  server.use(
    http.get("http://127.0.0.1:8000/analytics/approvals", () =>
      HttpResponse.json({
        pending: 1,
        approved: 2,
        rejected: 1,
        created: 4,
        approval_rate: 0.67,
        rejection_rate: 0.33,
        average_review_time_seconds: 45,
        oldest_pending_approval_age_seconds: 120,
        re_review_conflict_count: 0,
        approvals_by_action_type: { refund: 1 },
        approvals_by_queue: { Refunds: 1 },
        approvals_by_risk_level: { high: 1 },
      }),
    ),
    http.get("http://127.0.0.1:8000/approvals", ({ request }) => {
      if (status === 403) {
        return HttpResponse.json({ detail: "Forbidden" }, { status });
      }
      const url = new URL(request.url);
      return HttpResponse.json({
        items: [approvalRow],
        page: Number(url.searchParams.get("page") ?? "1"),
        page_size: Number(url.searchParams.get("page_size") ?? "25"),
        total: 1,
        total_pages: 1,
      });
    }),
  );
}

describe("approvals page", () => {
  beforeEach(() => {
    replace.mockReset();
    params = new URLSearchParams();
    currentUser = {
      id: "supervisor-1",
      role: "supervisor",
      full_name: "Supervisor User",
    };
  });

  it("renders queue health, approval review cards, safe statuses, and UUID lookup", async () => {
    mockApprovals();

    renderPage();

    expect(await screen.findByText("Queue Health")).toBeInTheDocument();
    expect(await screen.findByText("Operational Reviews")).toBeInTheDocument();
    expect(screen.getAllByText("Pending").length).toBeGreaterThan(0);
    expect(screen.getByText("TICK-1001")).toBeInTheDocument();
    expect(screen.getByText("Legacy Manual Review")).toBeInTheDocument();
    expect(screen.getByText("Refund recommendation requires approval.")).toBeInTheDocument();
    expect(screen.getByText("High risk: inspect policy evidence before deciding")).toBeInTheDocument();
    expect(screen.getByText("SupGent AI")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review decision" })).toHaveAttribute(
      "href",
      "/dashboard/approvals/11111111-1111-4111-8111-111111111111",
    );
    expect(screen.getByText("Open approval by ID")).toBeInTheDocument();
  });

  it("updates URL-backed filters and pagination", async () => {
    mockApprovals();
    const user = userEvent.setup();

    renderPage();

    await screen.findByText("TICK-1001");
    await user.selectOptions(screen.getByLabelText("Status"), "pending");
    expect(replace).toHaveBeenLastCalledWith("/dashboard/approvals?status=pending&page=1");

    await user.selectOptions(screen.getByLabelText("Page size"), "50");
    expect(replace).toHaveBeenLastCalledWith("/dashboard/approvals?page_size=50&page=1");
  });

  it("renders forbidden state instead of an empty list for 403 responses", async () => {
    mockApprovals(403);
    currentUser = {
      id: "administrator-1",
      role: "administrator",
      full_name: "Administrator User",
    };

    renderPage();

    expect(await screen.findByText("Forbidden", {}, { timeout: 3_000 })).toBeInTheDocument();
    expect(screen.queryByText("No approvals match these filters")).not.toBeInTheDocument();
  });

  it("denies support agents in the frontend without calling approval APIs", async () => {
    currentUser = {
      id: "agent-1",
      role: "support_agent",
      full_name: "Support Agent",
    };
    let approvalCalls = 0;
    server.use(
      http.get("http://127.0.0.1:8000/approvals", () => {
        approvalCalls += 1;
        return HttpResponse.json({ detail: "Forbidden" }, { status: 403 });
      }),
      http.get("http://127.0.0.1:8000/analytics/approvals", () => {
        approvalCalls += 1;
        return HttpResponse.json({ detail: "Forbidden" }, { status: 403 });
      }),
    );

    renderPage();

    await waitFor(() =>
      expect(replace).toHaveBeenCalledWith(
        "/dashboard/tickets?notice=approval_access_restricted",
      ),
    );
    expect(approvalCalls).toBe(0);
  });
});
