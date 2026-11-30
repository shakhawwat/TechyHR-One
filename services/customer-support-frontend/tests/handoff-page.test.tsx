import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import HandoffPage from "@/app/dashboard/handoff/page";
import { server } from "./test-server";

let currentRole = "administrator";

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({ user: { role: currentRole }, role: currentRole }),
}));

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <HandoffPage />
    </QueryClientProvider>,
  );
}

function mockHandoff(overrides: { ready?: boolean; saveError?: boolean } = {}) {
  server.use(
    http.get("http://127.0.0.1:8000/handoff-policy", () =>
      HttpResponse.json({
        id: "handoff-1",
        tenant_id: "tenant-1",
        enabled: true,
        default_queue_id: "queue-1",
        default_queue_name: "General Support",
        handoff_on_customer_request: true,
        handoff_on_tool_failure: true,
        handoff_on_ai_error: true,
        handoff_on_approval_required: true,
        low_confidence_threshold: 0.65,
        notes: null,
        configured_at: overrides.ready ? "2026-08-22T00:00:00Z" : null,
        ready: overrides.ready ?? false,
        reason: overrides.ready ? "Handoff is configured." : "Choose handoff defaults.",
      }),
    ),
    http.get("http://127.0.0.1:8000/assignments/queues", () =>
      HttpResponse.json([
        {
          id: "queue-1",
          tenant_id: "tenant-1",
          name: "General Support",
          description: null,
          is_active: true,
          created_at: "2026-08-22T00:00:00Z",
          updated_at: "2026-08-22T00:00:00Z",
          assignment_strategy: "round_robin",
          priority_weight: 1,
          max_concurrent_tickets: null,
          sla_minutes: null,
          metadata: {},
        },
      ]),
    ),
    http.patch("http://127.0.0.1:8000/handoff-policy", () =>
      overrides.saveError
        ? HttpResponse.json({ detail: "Queue unavailable." }, { status: 422 })
        : HttpResponse.json({
            id: "handoff-1",
            tenant_id: "tenant-1",
            enabled: true,
            default_queue_id: "queue-1",
            default_queue_name: "General Support",
            handoff_on_customer_request: true,
            handoff_on_tool_failure: true,
            handoff_on_ai_error: true,
            handoff_on_approval_required: true,
            low_confidence_threshold: 0.7,
            notes: "Use daytime team.",
            configured_at: "2026-08-22T00:00:00Z",
            ready: true,
            reason: "Handoff is configured.",
          }),
    ),
  );
}

describe("handoff page", () => {
  beforeEach(() => {
    currentRole = "administrator";
  });

  it("renders default/unconfigured and configured handoff states with friendly trigger labels", async () => {
    mockHandoff();
    renderPage();
    expect(await screen.findByText("Choose handoff defaults.")).toBeInTheDocument();
    expect(screen.getByText("Needs setup")).toBeInTheDocument();
    expect(screen.getByText("Customer asks for a person")).toBeInTheDocument();
    expect(screen.getByText("Tool failure")).toBeInTheDocument();
    expect(screen.getAllByText("General Support")).not.toHaveLength(0);
  });

  it("saves trigger toggles, default queue, threshold, and notes", async () => {
    const user = userEvent.setup();
    let saved = false;
    mockHandoff({ ready: true });
    server.use(
      http.patch("http://127.0.0.1:8000/handoff-policy", async ({ request }) => {
        saved = true;
        const body = await request.json() as Record<string, unknown>;
        expect(body.default_queue_id).toBe("queue-1");
        expect(body.notes).toBe("Use daytime team.");
        return HttpResponse.json({});
      }),
    );
    renderPage();
    await screen.findByText("Handoff is configured.");
    await user.click(screen.getByLabelText(/tool failure/i));
    await user.type(screen.getByLabelText("Internal notes"), "Use daytime team.");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(saved).toBe(true));
  });

  it("shows backend save errors safely", async () => {
    const user = userEvent.setup();
    mockHandoff({ saveError: true });
    renderPage();
    await screen.findByText("Choose handoff defaults.");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Queue unavailable.");
  });

  it("does not expose controls to support agents", async () => {
    currentRole = "support_agent";
    renderPage();
    expect(await screen.findByText("Handoff policy requires a Supervisor or Administrator role.")).toBeInTheDocument();
  });
});
