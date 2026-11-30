import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ClaimPageClient } from "@/app/support/claim/claim-page-client";
import CustomerTicketDetailPage from "@/app/support/tickets/[ticketId]/page";
import CustomerTicketsPage from "@/app/support/tickets/page";
import { customerTokenStore, tokenStore } from "@/lib/api/auth";
import { server } from "./test-server";

const replace = vi.fn();
const routeTicketId = "ticket-1";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  useParams: () => ({ ticketId: routeTicketId }),
}));

function renderWithQuery(ui: React.ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      {ui}
    </QueryClientProvider>,
  );
}

describe("customer portal pages", () => {
  beforeEach(() => {
    replace.mockReset();
    tokenStore.clear();
    customerTokenStore.clear();
  });

  it("exchanges a portal claim and stores the returned token", async () => {
    server.use(
      http.post("http://127.0.0.1:8000/customer/portal/claims/exchange", async ({ request }) => {
        expect(await request.json()).toEqual({ token: "claim-token" });
        return HttpResponse.json({
          access_token: "customer-access-token",
          token_type: "bearer",
          expires_in: 1800,
          ticket_id: "ticket-1",
          redirect_url: "/support/tickets/ticket-1",
        });
      }),
    );

    renderWithQuery(<ClaimPageClient token="claim-token" />);

    expect(await screen.findByText("Redirecting to your ticket…")).toBeInTheDocument();
    await waitFor(() => expect(customerTokenStore.get()).toBe("customer-access-token"));
    expect(tokenStore.get()).toBeNull();
    expect(replace).toHaveBeenCalledWith("/support/tickets/ticket-1");
  });

  it("renders customer ticket list entries", async () => {
    customerTokenStore.set("customer-access-token");
    server.use(
      http.get("http://127.0.0.1:8000/customer/tickets", () =>
        HttpResponse.json({
          items: [
            {
              ticket_id: "ticket-1",
              ticket_number: "TKT-1001",
              subject: "Delayed order update",
              safe_status_code: "waiting_for_you",
              safe_status_label: "Waiting for you",
              created_at: "2026-07-18T10:00:00Z",
              updated_at: "2026-07-18T11:00:00Z",
              last_message_preview: "Please send a photo of the package.",
              last_message_at: "2026-07-18T11:00:00Z",
            },
          ],
          page: 1,
          page_size: 25,
          total: 1,
          total_pages: 1,
        }),
      ),
    );

    renderWithQuery(<CustomerTicketsPage />);

    expect(await screen.findByText("Delayed order update")).toBeInTheDocument();
    expect(screen.getByText("Waiting for you")).toBeInTheDocument();
    expect(screen.getByText("Please send a photo of the package.")).toBeInTheDocument();
  });

  it("renders ticket conversation and sends a follow-up", async () => {
    customerTokenStore.set("customer-access-token");
    const user = userEvent.setup();
    let readReceiptCalls = 0;

    server.use(
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1", () =>
        HttpResponse.json({
          ticket_id: "ticket-1",
          ticket_number: "TKT-1001",
          subject: "Delayed order update",
          safe_category_label: "Shipping",
          safe_status_code: "open",
          safe_status_label: "Open",
          created_at: "2026-07-18T10:00:00Z",
          updated_at: "2026-07-18T11:00:00Z",
          conversation_id: "conversation-1",
          can_reply: true,
          reply_block_reason: null,
        }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/messages", () =>
        HttpResponse.json({
          conversation_id: "conversation-1",
          messages: [
            {
              message_id: "message-1",
              sender_type: "support_agent",
              sender_name: "Support Team",
              content: "Please send a photo of the package.",
              created_at: "2026-07-18T11:00:00Z",
            },
          ],
        }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/events", () =>
        new HttpResponse(": connected\n\n", {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/presence", () =>
        HttpResponse.json({ presence: "online" }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/typing", () =>
        HttpResponse.json({ is_typing: false }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/messages", async ({ request }) => {
        const payload = await request.json() as { content: string; idempotency_key: string };
        expect(payload.content).toBe("Here is the photo you asked for.");
        expect(payload.idempotency_key).toBeTruthy();
        return HttpResponse.json({
          ticket_id: "ticket-1",
          conversation_id: "conversation-1",
          message: {
            message_id: "message-2",
            sender_type: "customer",
            sender_name: "You",
            content: payload.content,
            created_at: "2026-07-18T11:30:00Z",
          },
          safe_status_code: "in_progress",
          safe_status_label: "In progress",
          can_reply: true,
          reply_block_reason: null,
        }, { status: 201 });
      }),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/messages/message-1/read", () => {
        readReceiptCalls += 1;
        return HttpResponse.json({ message_id: "message-1", read_at: "2026-07-18T11:01:00Z" });
      }),
    );

    renderWithQuery(<CustomerTicketDetailPage />);

    expect(await screen.findByText("Delayed order update")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Send a follow-up"), "Here is the photo you asked for.");
    await user.click(screen.getByRole("button", { name: "Send follow-up" }));

    await waitFor(() => {
      expect(screen.getByLabelText("Send a follow-up")).toHaveValue("");
    });
    await waitFor(() => expect(readReceiptCalls).toBe(1));
    window.dispatchEvent(new Event("focus"));
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(readReceiptCalls).toBe(1);
  });

  it("shows a truthful waiting state when no support agent is assigned", async () => {
    customerTokenStore.set("customer-access-token");

    server.use(
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1", () =>
        HttpResponse.json({
          ticket_id: "ticket-1",
          ticket_number: "TKT-1001",
          subject: "Unassigned support request",
          safe_category_label: "Technical",
          safe_status_code: "open",
          safe_status_label: "Open",
          created_at: "2026-07-18T10:00:00Z",
          updated_at: "2026-07-18T11:00:00Z",
          conversation_id: "conversation-1",
          can_reply: true,
          reply_block_reason: null,
          assigned_to_id: null,
          assigned_agent_name: null,
        }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/messages", () =>
        HttpResponse.json({ conversation_id: "conversation-1", messages: [] }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/events", () =>
        new HttpResponse(": connected\n\n", {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/presence", () =>
        HttpResponse.json({ presence: "online" }),
      ),
    );

    renderWithQuery(<CustomerTicketDetailPage />);

    expect(await screen.findByText("Waiting for a support specialist")).toBeInTheDocument();
    expect(screen.getByText("We’ll show assignment details here when a specialist is assigned.")).toBeInTheDocument();
    expect(screen.queryByText("Connecting...")).not.toBeInTheDocument();
    expect(screen.queryByText("Support offline")).not.toBeInTheDocument();
  });

  it("shows assigned agent offline state without claiming it is connecting", async () => {
    customerTokenStore.set("customer-access-token");

    server.use(
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1", () =>
        HttpResponse.json({
          ticket_id: "ticket-1",
          ticket_number: "TKT-1001",
          subject: "Assigned support request",
          safe_category_label: "Technical",
          safe_status_code: "assigned",
          safe_status_label: "Assigned",
          created_at: "2026-07-18T10:00:00Z",
          updated_at: "2026-07-18T11:00:00Z",
          conversation_id: "conversation-1",
          can_reply: true,
          reply_block_reason: null,
          assigned_to_id: "agent-1",
          assigned_agent_name: "Mina Rahman",
        }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/messages", () =>
        HttpResponse.json({ conversation_id: "conversation-1", messages: [] }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/events", () =>
        new HttpResponse(": connected\n\n", {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/presence", () =>
        HttpResponse.json({ presence: "online" }),
      ),
    );

    renderWithQuery(<CustomerTicketDetailPage />);

    expect(await screen.findByText("Mina Rahman")).toBeInTheDocument();
    expect(screen.getByText("Currently offline")).toBeInTheDocument();
    expect(screen.queryByText("Connecting...")).not.toBeInTheDocument();
    expect(screen.queryByText("Support offline")).not.toBeInTheDocument();
  });

  it("shows assigned support as online only after presence proves it", async () => {
    customerTokenStore.set("customer-access-token");
    const presenceEvent = [
      ": connected\n\n",
      "event: presence.changed\n",
      "data: {",
      "\"event_id\":\"evt-presence-1\",",
      "\"event_type\":\"presence.changed\",",
      "\"ticket_id\":\"ticket-1\",",
      "\"actor_role\":\"support\",",
      "\"presence\":\"online\",",
      "\"occurred_at\":\"2026-07-18T11:01:00Z\"",
      "}\n\n",
    ].join("");

    server.use(
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1", () =>
        HttpResponse.json({
          ticket_id: "ticket-1",
          ticket_number: "TKT-1001",
          subject: "Assigned online support request",
          safe_category_label: "Technical",
          safe_status_code: "assigned",
          safe_status_label: "Assigned",
          created_at: "2026-07-18T10:00:00Z",
          updated_at: "2026-07-18T11:00:00Z",
          conversation_id: "conversation-1",
          can_reply: true,
          reply_block_reason: null,
          assigned_to_id: "agent-1",
          assigned_agent_name: "Mina Rahman",
        }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/messages", () =>
        HttpResponse.json({ conversation_id: "conversation-1", messages: [] }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/events", () =>
        new HttpResponse(presenceEvent, {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/presence", () =>
        HttpResponse.json({ presence: "online" }),
      ),
    );

    renderWithQuery(<CustomerTicketDetailPage />);

    expect(await screen.findByText("Mina Rahman")).toBeInTheDocument();
    expect(await screen.findByText("Online")).toBeInTheDocument();
  });

  it("asks for resolution confirmation before showing feedback", async () => {
    customerTokenStore.set("customer-access-token");
    const user = userEvent.setup();
    let confirmed = false;

    server.use(
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1", () =>
        HttpResponse.json({
          ticket_id: "ticket-1",
          ticket_number: "TKT-1001",
          subject: "Resolved shipment question",
          safe_category_label: "Shipping",
          safe_status_code: confirmed ? "resolved" : "resolution_proposed",
          safe_status_label: confirmed ? "Resolved" : "Resolution proposed",
          created_at: "2026-07-18T10:00:00Z",
          updated_at: "2026-07-18T11:00:00Z",
          conversation_id: "conversation-1",
          can_reply: true,
          reply_block_reason: null,
          feedback_state: confirmed ? "requested" : "eligible",
          resolution_confirmation_required: !confirmed,
          feedback_requested: confirmed,
          has_feedback: false,
        }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/messages", () =>
        HttpResponse.json({ conversation_id: "conversation-1", messages: [] }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/events", () =>
        new HttpResponse(": connected\n\n", {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/presence", () =>
        HttpResponse.json({ presence: "online" }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/resolution-confirmation", async ({ request }) => {
        expect(await request.json()).toEqual({ resolved: true });
        confirmed = true;
        return HttpResponse.json({
          ticket_id: "ticket-1",
          safe_status_code: "resolved",
          safe_status_label: "Resolved",
          feedback_state: "requested",
          message: "Please share feedback.",
          can_reply: true,
          reply_block_reason: null,
        });
      }),
    );

    renderWithQuery(<CustomerTicketDetailPage />);

    expect(await screen.findByText("Did this resolve your issue?")).toBeInTheDocument();
    expect(screen.queryByText("How was your support experience?")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Yes, it’s resolved" }));
    expect(await screen.findByText("How was your support experience?")).toBeInTheDocument();
  });

  it("keeps support open on negative resolution confirmation", async () => {
    customerTokenStore.set("customer-access-token");
    const user = userEvent.setup();
    let reopened = false;

    server.use(
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1", () =>
        HttpResponse.json({
          ticket_id: "ticket-1",
          ticket_number: "TKT-1001",
          subject: "Still not fixed",
          safe_category_label: "Shipping",
          safe_status_code: reopened ? "open" : "resolution_proposed",
          safe_status_label: reopened ? "Open" : "Resolution proposed",
          created_at: "2026-07-18T10:00:00Z",
          updated_at: "2026-07-18T11:00:00Z",
          conversation_id: "conversation-1",
          can_reply: true,
          reply_block_reason: null,
          feedback_state: reopened ? "not_requested" : "eligible",
          resolution_confirmation_required: !reopened,
          feedback_requested: false,
          has_feedback: false,
        }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/messages", () =>
        HttpResponse.json({ conversation_id: "conversation-1", messages: [] }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/events", () =>
        new HttpResponse(": connected\n\n", {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/presence", () =>
        HttpResponse.json({ presence: "online" }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/resolution-confirmation", async ({ request }) => {
        expect(await request.json()).toEqual({ resolved: false });
        reopened = true;
        return HttpResponse.json({
          ticket_id: "ticket-1",
          safe_status_code: "open",
          safe_status_label: "Open",
          feedback_state: "not_requested",
          message: "We will continue helping.",
          can_reply: true,
          reply_block_reason: null,
        });
      }),
    );

    renderWithQuery(<CustomerTicketDetailPage />);

    await user.click(await screen.findByRole("button", { name: "No, I still need help" }));
    await waitFor(() => expect(screen.queryByText("Did this resolve your issue?")).not.toBeInTheDocument());
    expect(screen.queryByText("How was your support experience?")).not.toBeInTheDocument();
  });

  it("submits feedback only when requested and thanks after reload", async () => {
    customerTokenStore.set("customer-access-token");
    const user = userEvent.setup();
    let hasFeedback = false;

    server.use(
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1", () =>
        HttpResponse.json({
          ticket_id: "ticket-1",
          ticket_number: "TKT-1001",
          subject: "Feedback requested",
          safe_category_label: "Shipping",
          safe_status_code: hasFeedback ? "closed" : "resolved",
          safe_status_label: hasFeedback ? "Closed" : "Resolved",
          created_at: "2026-07-18T10:00:00Z",
          updated_at: "2026-07-18T11:00:00Z",
          conversation_id: "conversation-1",
          can_reply: !hasFeedback,
          reply_block_reason: hasFeedback ? "This ticket is closed." : null,
          feedback_state: hasFeedback ? "submitted" : "requested",
          resolution_confirmation_required: false,
          feedback_requested: !hasFeedback,
          has_feedback: hasFeedback,
        }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/messages", () =>
        HttpResponse.json({ conversation_id: "conversation-1", messages: [] }),
      ),
      http.get("http://127.0.0.1:8000/customer/tickets/ticket-1/events", () =>
        new HttpResponse(": connected\n\n", {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/presence", () =>
        HttpResponse.json({ presence: "online" }),
      ),
      http.post("http://127.0.0.1:8000/customer/tickets/ticket-1/feedback", async ({ request }) => {
        expect(await request.json()).toEqual({ rating: 5, comment: "" });
        hasFeedback = true;
        return HttpResponse.json({
          id: "feedback-1",
          ticket_id: "ticket-1",
          rating: 5,
          comment: "",
          created_at: "2026-07-18T11:10:00Z",
        }, { status: 201 });
      }),
    );

    renderWithQuery(<CustomerTicketDetailPage />);

    expect(await screen.findByText("How was your support experience?")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Rate 5 stars" }));
    await user.click(screen.getByRole("button", { name: "Submit" }));
    expect(await screen.findByText("Thank you for your feedback!")).toBeInTheDocument();
    expect(screen.queryByText("How was your support experience?")).not.toBeInTheDocument();
  });
});
