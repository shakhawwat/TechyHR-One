import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AIControlsPage from "@/app/dashboard/safety/page";
import { server } from "./test-server";

let currentRole = "administrator";

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({ user: { role: currentRole }, role: currentRole }),
}));

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <AIControlsPage />
    </QueryClientProvider>,
  );
}

function mockAI(overrides: { masterPaused?: boolean; policyReject?: boolean } = {}) {
  server.use(
    http.get("http://127.0.0.1:8000/ai/configuration", () =>
      HttpResponse.json({
        id: "ai-1",
        tenant_id: "tenant-1",
        display_name: "SupGent AI",
        enabled_for_new_conversations: true,
        default_autonomy_level: "approval_gated",
        tone: "professional",
        primary_language: "English",
        response_style: "concise",
        require_citations_when_available: true,
        allow_proactive_messages: false,
        max_runtime_seconds: 60,
        max_tool_iterations: 5,
        effective_enabled: !overrides.masterPaused,
        effective_ai_mode: overrides.masterPaused ? "paused" : "enabled",
        workspace_ai_enabled: !overrides.masterPaused,
        master_ai_state_acknowledged_at: null,
        configured_at: "2026-08-22T00:00:00Z",
        ready: true,
        reason: "AI is configured.",
        blocking_reason: null,
      }),
    ),
    http.get("http://127.0.0.1:8000/workspace/ai-configuration", () =>
      HttpResponse.json({
        tenant_id: "tenant-1",
        ai_enabled: !overrides.masterPaused,
        effective_ai_mode: overrides.masterPaused ? "paused" : "enabled",
        blocking_reason: overrides.masterPaused ? "Paused by workspace admin." : null,
      }),
    ),
    http.get("http://127.0.0.1:8000/ai/action-policies", () =>
      HttpResponse.json([
        {
          id: "policy-1",
          tenant_id: "tenant-1",
          action_type: "refund_recommendation",
          autonomy_level: "approval_gated",
          effective_autonomy_level: "approval_gated",
          is_enabled: true,
          effective_enabled: true,
          approval_required: true,
          approval_threshold: null,
          effective_ai_mode: "enabled",
          reason: "Configured.",
        },
      ]),
    ),
    http.get("http://127.0.0.1:8000/entitlements", () =>
      HttpResponse.json({ plan: "business", status: "trialing", subscription_status: "trialing", trial_days_remaining: 14, trial_ends_at: null, entitlements: { autonomous_ai: true }, limits: {} }),
    ),
    http.patch("http://127.0.0.1:8000/workspace/ai-configuration", () =>
      HttpResponse.json({ tenant_id: "tenant-1", ai_enabled: false, effective_ai_mode: "paused", blocking_reason: "Paused by workspace admin." }),
    ),
    http.patch("http://127.0.0.1:8000/ai/configuration", () =>
      HttpResponse.json({}),
    ),
    http.patch("http://127.0.0.1:8000/ai/action-policies/refund_recommendation", () =>
      overrides.policyReject
        ? HttpResponse.json({ detail: "Autonomy not available." }, { status: 422 })
        : HttpResponse.json({}),
    ),
  );
}

describe("AI Controls page", () => {
  beforeEach(() => {
    currentRole = "administrator";
  });

  it("renders master live state, autonomy labels, entitlements, and action policies", async () => {
    mockAI();
    renderPage();
    expect(await screen.findByRole("heading", { name: "AI Controls" })).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getAllByText("Approval required").length).toBeGreaterThan(0);
    expect(screen.getByText("Business · Trialing")).toBeInTheDocument();
    expect(screen.getByText("Refund Recommendation")).toBeInTheDocument();
  });

  it("shows master paused and allows safe master toggle and config save", async () => {
    const user = userEvent.setup();
    let masterPatched = false;
    let configPatched = false;
    mockAI({ masterPaused: true });
    server.use(
      http.patch("http://127.0.0.1:8000/workspace/ai-configuration", () => {
        masterPatched = true;
        return HttpResponse.json({ tenant_id: "tenant-1", ai_enabled: true, effective_ai_mode: "enabled", blocking_reason: null });
      }),
      http.patch("http://127.0.0.1:8000/ai/configuration", () => {
        configPatched = true;
        return HttpResponse.json({});
      }),
    );
    renderPage();
    expect(await screen.findByText("Paused")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Resume AI" }));
    await waitFor(() => expect(masterPatched).toBe(true));
    await user.clear(screen.getByLabelText("Tone"));
    await user.type(screen.getByLabelText("Tone"), "friendly");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(configPatched).toBe(true));
  });

  it("shows safe backend rejection for action policy updates", async () => {
    const user = userEvent.setup();
    mockAI({ policyReject: true });
    renderPage();
    await screen.findByText("Refund Recommendation");
    await user.selectOptions(screen.getAllByDisplayValue("Approval required")[1], "autonomous");
    expect(await screen.findByRole("alert")).toHaveTextContent("Autonomy not available.");
  });
});
