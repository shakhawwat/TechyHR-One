import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ChannelsPage from "@/app/dashboard/channels/page";
import { server } from "./test-server";

let currentRole = "administrator";

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({ user: { role: currentRole }, role: currentRole }),
}));

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <ChannelsPage />
    </QueryClientProvider>,
  );
}

function channel(overrides: Record<string, unknown> = {}) {
  return {
    id: "channel-1",
    tenant_id: "tenant-1",
    name: "Web chat",
    display_name: "Web chat",
    type: "web_chat",
    status: "connected",
    health: "healthy",
    is_enabled: true,
    is_primary: true,
    configuration: {},
    public_identifier: "public-web",
    external_account_id: null,
    external_account_name: null,
    connected_at: "2026-08-22T00:00:00Z",
    disconnected_at: null,
    last_error: null,
    last_health_check_at: null,
    ai_eligible: true,
    ai_block_reason: null,
    entitlement_available: true,
    entitlement_block_reason: null,
    created_at: "2026-08-22T00:00:00Z",
    updated_at: "2026-08-22T00:00:00Z",
    ...overrides,
  };
}

describe("channels page", () => {
  beforeEach(() => {
    currentRole = "administrator";
  });

  it("renders connected, email pending, error, and disabled channel states truthfully", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/channels", () =>
        HttpResponse.json([
          channel(),
          channel({ id: "email-1", name: "Email", display_name: "Email", type: "email", status: "pending", ai_eligible: false, ai_block_reason: "Provider setup required." }),
          channel({ id: "error-1", name: "Shopify", display_name: "Shopify", type: "shopify", status: "error", last_error: "Safe provider error." }),
          channel({ id: "disabled-1", name: "API", display_name: "API", type: "api", is_enabled: false, status: "disconnected" }),
        ]),
      ),
    );

    renderPage();

    expect(await screen.findAllByText("Connected")).not.toHaveLength(0);
    expect(screen.getByText("Provider setup required. Email is not connected until the backend confirms it.")).toBeInTheDocument();
    expect(screen.getByText("Last error: Safe provider error.")).toBeInTheDocument();
    expect(screen.getAllByText("Disabled")).not.toHaveLength(0);
  });

  it("creates, connects, disconnects, and disables channels through backend APIs", async () => {
    const user = userEvent.setup();
    let channelStatus = "disconnected";
    let createCalled = false;
    let connectCalled = false;
    let disconnectCalled = false;
    let patchCalled = false;
    server.use(
      http.get("http://127.0.0.1:8000/channels", () => HttpResponse.json([channel({ status: channelStatus, connected_at: channelStatus === "connected" ? "2026-08-22T00:00:00Z" : null })])),
      http.post("http://127.0.0.1:8000/channels", async ({ request }) => {
        createCalled = true;
        const body = await request.json() as Record<string, unknown>;
        expect(body.type).toBe("web_chat");
        return HttpResponse.json(channel({ id: "created-1", status: "pending" }), { status: 201 });
      }),
      http.post("http://127.0.0.1:8000/channels/channel-1/connect", () => {
        connectCalled = true;
        channelStatus = "connected";
        return HttpResponse.json({ channel: channel({ status: "connected" }) });
      }),
      http.post("http://127.0.0.1:8000/channels/channel-1/disconnect", () => {
        disconnectCalled = true;
        channelStatus = "disconnected";
        return HttpResponse.json({ channel: channel({ status: "disconnected" }) });
      }),
      http.patch("http://127.0.0.1:8000/channels/channel-1", () => {
        patchCalled = true;
        return HttpResponse.json(channel({ is_enabled: false }));
      }),
    );

    renderPage();

    await user.click(await screen.findByRole("button", { name: "Add channel" }));
    await waitFor(() => expect(createCalled).toBe(true));
    await user.click(screen.getByRole("button", { name: "Connect" }));
    await waitFor(() => expect(connectCalled).toBe(true));
    await user.click(screen.getByRole("button", { name: "Disconnect" }));
    await waitFor(() => expect(disconnectCalled).toBe(true));
    await user.click(screen.getByRole("button", { name: "Disable" }));
    await waitFor(() => expect(patchCalled).toBe(true));
  });

  it("shows a role access state for support agents", async () => {
    currentRole = "support_agent";
    renderPage();
    expect(await screen.findByText("Workspace channel settings require a Supervisor or Administrator role.")).toBeInTheDocument();
  });
});
