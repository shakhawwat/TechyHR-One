import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import TicketsPage from "@/app/dashboard/tickets/page";
import { server } from "./test-server";

const replace = vi.fn();
let params = new URLSearchParams();
let currentRole: "administrator" | "supervisor" | "support_agent" = "support_agent";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  useSearchParams: () => params,
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({
    user: { role: currentRole },
    status: "authenticated",
    token: "staff-token",
  }),
}));

function inboxItem(overrides: Record<string, unknown> = {}) {
  return {
    ticket_id: "11111111-1111-4111-8111-111111111111",
    conversation_id: "33333333-3333-4333-8333-333333333333",
    customer_id: "22222222-2222-4222-8222-222222222222",
    customer_name: "Amina Rahman",
    customer_email: "amina@example.com",
    ticket_number: "TKT-1001",
    status: "open",
    priority: "high",
    queue_id: "queue-refunds",
    queue_name: "Refunds",
    support_channel_id: "channel-web",
    support_channel_name: "Website chat",
    channel: "web_chat",
    owner_type: "ai",
    assigned_agent_id: null,
    assigned_agent_name: null,
    runtime_state: "ai_working",
    ai_activity_state: "drafting",
    waiting_approval: false,
    handoff_state: null,
    sla_status: "healthy",
    unread: true,
    latest_message_preview: "Here is the information you requested.",
    latest_message_timestamp: "2026-07-18T10:09:00Z",
    updated_at: "2026-07-18T10:10:00Z",
    tags: [],
    ...overrides,
  };
}

function mockInbox(items = [inboxItem()], meta: Record<string, number> = {}) {
  let calls = 0;
  server.use(
    http.get("http://127.0.0.1:8000/dashboard/inbox", () => {
      calls += 1;
      return HttpResponse.json({
        items,
        page: meta.page ?? 1,
        page_size: meta.page_size ?? 25,
        total: meta.total ?? items.length,
        total_pages: meta.total_pages ?? 1,
      });
    }),
  );
  return () => calls;
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <TicketsPage />
    </QueryClientProvider>,
  );
}

describe("tickets page dashboard inbox", () => {
  beforeEach(() => {
    replace.mockReset();
    params = new URLSearchParams();
    currentRole = "support_agent";
  });

  it("renders populated operational rows from GET /dashboard/inbox", async () => {
    const calls = mockInbox();

    renderPage();

    expect(await screen.findByText("Amina Rahman")).toBeInTheDocument();
    expect(screen.getByText("Here is the information you requested.")).toBeInTheDocument();
    expect(screen.getAllByText("SupGent AI").length).toBeGreaterThan(0);
    expect(screen.getAllByText("AI handling").length).toBeGreaterThan(0);
    expect(screen.getByText("Unread")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Amina Rahman/ })).toHaveAttribute(
      "href",
      "/dashboard/tickets/11111111-1111-4111-8111-111111111111/workspace?conversation_id=33333333-3333-4333-8333-333333333333",
    );
    expect(calls()).toBe(1);
  });

  it("renders AI, human, unassigned, approval, handoff, and SLA risk signals", async () => {
    mockInbox([
      inboxItem({ customer_name: "AI Customer", owner_type: "ai", runtime_state: "ai_working" }),
      inboxItem({
        ticket_id: "44444444-4444-4444-8444-444444444444",
        conversation_id: "55555555-5555-4555-8555-555555555555",
        customer_name: "Human Customer",
        owner_type: "human",
        assigned_agent_name: "Mina Rahman",
        runtime_state: "human_working",
        waiting_approval: true,
      }),
      inboxItem({
        ticket_id: "66666666-6666-4666-8666-666666666666",
        conversation_id: "77777777-7777-4777-8777-777777777777",
        customer_name: "Unassigned Customer",
        owner_type: "unassigned",
        runtime_state: "handoff_pending",
        handoff_state: "pending",
        sla_status: "breached",
      }),
    ]);

    renderPage();

    expect(await screen.findByText("AI Customer")).toBeInTheDocument();
    expect(screen.getByText("Mina Rahman")).toBeInTheDocument();
    expect(screen.getAllByText("Unassigned").length).toBeGreaterThan(0);
    expect(screen.getByText("Approval")).toBeInTheDocument();
    expect(screen.getByText("Pending")).toBeInTheDocument();
    expect(screen.getByText("Breached")).toBeInTheDocument();
  });

  it("shows zero state for empty inbox", async () => {
    mockInbox([]);

    renderPage();

    expect(await screen.findByText("You're all caught up")).toBeInTheDocument();
    expect(screen.getByText("No customer conversations need your attention right now. New conversations will appear here automatically.")).toBeInTheDocument();
  });

  it("maps quick filters to backend query parameters", async () => {
    const seen: string[] = [];
    server.use(
      http.get("http://127.0.0.1:8000/dashboard/inbox", ({ request }) => {
        seen.push(new URL(request.url).search);
        return HttpResponse.json({ items: [], page: 1, page_size: 25, total: 0, total_pages: 1 });
      }),
    );
    const user = userEvent.setup();
    renderPage();

    await screen.findByText("You're all caught up");
    await user.click(screen.getByRole("button", { name: /Waiting approval/i }));

    expect(replace).toHaveBeenLastCalledWith("/dashboard/tickets?view=approval&waiting_approval=true&page=1");
    expect(seen[0]).toBe("?page=1&page_size=25");
  });

  it("preserves server-side pagination controls", async () => {
    mockInbox([inboxItem()], { page: 2, page_size: 25, total: 75, total_pages: 3 });
    params = new URLSearchParams("page=2");

    renderPage();

    expect(await screen.findByText("Amina Rahman")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Next page$/i }));
    expect(replace).toHaveBeenLastCalledWith("/dashboard/tickets?page=3");
  });

  it("shows contained error with retry", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/dashboard/inbox", () =>
        HttpResponse.json({ detail: "Nope" }, { status: 500 }),
      ),
    );

    renderPage();

    expect(await screen.findByText("The dashboard inbox endpoint did not return data.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /retry/i })).toBeInTheDocument();
  });

  it("renders administrator route as inspection, not execution work", async () => {
    currentRole = "administrator";
    mockInbox([inboxItem({ customer_name: "Admin drill-down customer" })]);

    renderPage();

    expect(await screen.findByText("Ticket Inspection")).toBeInTheDocument();
    expect(await screen.findByText("Admin drill-down customer")).toBeInTheDocument();
    expect(screen.getByText("Inspect conversation")).toBeInTheDocument();
    expect(screen.queryByText("Needs your response")).not.toBeInTheDocument();
  });
});
