import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactElement } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import MemoryPage from "@/app/dashboard/memory/page";
import SafetyPage from "@/app/dashboard/safety/page";
import { server } from "./test-server";

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({
    user: { role: "supervisor" },
    role: "supervisor",
  }),
}));

function renderWithQueryClient(page: ReactElement) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      {page}
    </QueryClientProvider>,
  );
}

function mockAIControls() {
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
        effective_enabled: true,
        effective_ai_mode: "enabled",
        workspace_ai_enabled: true,
        master_ai_state_acknowledged_at: null,
        configured_at: "2026-08-22T00:00:00Z",
        ready: true,
        reason: "AI is configured.",
        blocking_reason: null,
      }),
    ),
    http.get("http://127.0.0.1:8000/workspace/ai-configuration", () =>
      HttpResponse.json({ tenant_id: "tenant-1", ai_enabled: true, effective_ai_mode: "enabled", blocking_reason: null }),
    ),
    http.get("http://127.0.0.1:8000/ai/action-policies", () => HttpResponse.json([])),
    http.get("http://127.0.0.1:8000/entitlements", () =>
      HttpResponse.json({ plan: "business", status: "trialing", subscription_status: "trialing", trial_days_remaining: 14, trial_ends_at: null, entitlements: {}, limits: {} }),
    ),
  );
}

function mockKnowledge() {
  server.use(
    http.get("http://127.0.0.1:8000/knowledge/readiness", () =>
      HttpResponse.json({ ready: true, reason: "Knowledge is ready.", active_documents: 1, usable_documents: 1, embedded_chunks: 2, usable_chunks: 2 }),
    ),
    http.get("http://127.0.0.1:8000/knowledge/documents", () =>
      HttpResponse.json([
        {
          id: "doc-1",
          title: "Refund policy",
          slug: "refund-policy",
          description: null,
          original_content: "Refunds are available within 30 days.",
          document_type: "refund",
          language: "en",
          mime_type: "text/plain",
          status: "active",
          tags: [],
          chunks: [],
          document_metadata: {},
          content_hash: "hash",
          source_name: null,
          source_uri: null,
          processing_error: null,
          version: 1,
          activated_at: "2026-08-22T00:00:00Z",
          activated_by_id: null,
          archived_at: null,
          created_by_id: null,
          created_at: "2026-08-22T00:00:00Z",
          updated_at: "2026-08-22T00:00:00Z",
        },
      ]),
    ),
  );
}

describe("settings pages avoid unsupported analytics placeholders", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("does not present unsupported safety analytics as factual zeroes", async () => {
    mockAIControls();
    renderWithQueryClient(<SafetyPage />);

    expect(await screen.findByRole("heading", { name: "AI Controls" })).toBeInTheDocument();
    expect(screen.queryByText("Unsupported claims")).not.toBeInTheDocument();
    expect(screen.queryByText("Approval bypass attempts")).not.toBeInTheDocument();
    expect(screen.queryByText("Invalid lifecycle")).not.toBeInTheDocument();
    expect(screen.queryByText("Failed assignments")).not.toBeInTheDocument();
    expect(screen.queryByText("Prohibited memory")).not.toBeInTheDocument();
  });

  it("does not present unsupported prohibited-memory rejection counts as factual zeroes", async () => {
    mockKnowledge();
    renderWithQueryClient(<MemoryPage />);

    expect(await screen.findByText("Knowledge readiness")).toBeInTheDocument();
    expect(screen.queryByText("Prohibited rejected")).not.toBeInTheDocument();
    expect(screen.queryByText("Active memories")).not.toBeInTheDocument();
  });
});
