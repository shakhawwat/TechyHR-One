import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import SupportPage from "@/app/support/page";
import { server } from "./test-server";

const replaceMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: replaceMock,
  }),
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

const responseFixture = {
  customer_id: "11111111-1111-4111-8111-111111111111",
  order_id: "22222222-2222-4222-8222-222222222222",
  conversation_id: "33333333-3333-4333-8333-333333333333",
  message_id: "44444444-4444-4444-8444-444444444444",
  ticket_id: "55555555-5555-4555-8555-555555555555",
  ticket_number: "TKT-7825C2B6AB",
  agent_run_id: "66666666-6666-4666-8666-666666666666",
  ticket_status: "waiting_for_approval",
  workflow_status: "waiting_for_approval",
  portal_claim_token: "portal-claim-token",
  portal_claim_expires_at: "2026-07-18T12:00:00Z",
  portal_url: "/support/claim?token=portal-claim-token",
} as const;

function renderPage(search = "") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  window.history.pushState({}, "", `/support${search}`);

  return render(
    <QueryClientProvider client={queryClient}>
      <SupportPage />
    </QueryClientProvider>,
  );
}

describe("support page", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    replaceMock.mockReset();
    window.localStorage.clear();
    window.history.pushState({}, "", "/support");
  });

  it("handles continuous support workflow without a connect-to-support gate", async () => {
    const user = userEvent.setup();
    const seen: unknown[] = [];
    const exchangedClaims: unknown[] = [];
    server.use(
      http.post("http://127.0.0.1:8000/support/requests", async ({ request }) => {
        seen.push(await request.json());
        return HttpResponse.json(responseFixture, { status: 201 });
      }),
      http.post("http://127.0.0.1:8000/customer/portal/claims/exchange", async ({ request }) => {
        exchangedClaims.push(await request.json());
        return HttpResponse.json({
          access_token: "customer-access-token",
          expires_in: 3600,
          ticket_id: responseFixture.ticket_id,
          redirect_url: `/support/tickets/${responseFixture.ticket_id}`,
        });
      }),
    );
    server.use(
      http.post("http://127.0.0.1:8000/support/intake/evaluate", async ({ request }) => {
        const body = await request.json() as { email?: string | null };
        if (!body.email) {
          return HttpResponse.json({
            customer_identity: {},
            customer_verification_status: "not_verified",
            email_validation_status: "not_provided",
            order_verification_status: "order_candidate_found",
            alternative_order_evidence: {},
            known_fields: {
              issue_description: "I want to request a refund for my order.",
              order_number: "ORD-12345",
            },
            missing_fields: ["email"],
            verified_fields: {},
            unverified_fields: {},
            verification_attempts: 1,
            next_required_action: "REQUEST_EMAIL_AND_PRODUCT",
            customer_safe_message: "Thanks. What email address was used for that order?",
            internal_reason: null,
            order: null,
          }, { status: 200 });
        }
        return HttpResponse.json({
          customer_identity: {
            customer_name: "Amina Rahman",
          },
          customer_verification_status: "customer_matched",
          email_validation_status: "syntax_valid",
          order_verification_status: "order_verified",
          alternative_order_evidence: {},
          known_fields: {
            issue_description: "I want to request a refund for my order.",
            order_number: "ORD-12345",
            email: "amina@example.com",
          },
          missing_fields: [],
          verified_fields: {
            email_syntax: true,
            order_id: "22222222-2222-4222-8222-222222222222",
            order_number: "ORD-12345",
          },
          unverified_fields: {},
          verification_attempts: 1,
          next_required_action: "CONFIRM_VERIFIED_ORDER",
          customer_safe_message: "I verified the purchase details.",
          internal_reason: null,
          order: {
            id: "22222222-2222-4222-8222-222222222222",
            order_number: "ORD-12345",
            status: "shipped",
            payment_status: "paid",
            fulfillment_status: "fulfilled",
            currency: "USD",
            total_amount: "99.00",
            items: [{
              product_name: "Headphones",
              sku: "SKU-1",
              quantity: 1,
              unit_price: "99.00",
              total_price: "99.00",
            }],
          },
        }, { status: 200 });
      })
    );

    renderPage();

    expect(screen.getByText("Hi, I’m SupGent. Tell me what happened and I’ll help from here.")).toBeInTheDocument();

    const quickReply = screen.getByRole("button", { name: "I want to request a refund for my order." });
    await user.click(quickReply);

    expect(await screen.findByText("Thanks — I have the issue. What is your order number?")).toBeInTheDocument();

    const input = screen.getByLabelText("Chat message input");
    await user.type(input, "ORD-12345");
    await user.click(screen.getByLabelText("Send message"));

    expect(await screen.findByText("Thanks. What email address was used for that order?")).toBeInTheDocument();

    await user.type(input, "amina@example.com");
    await user.click(screen.getByLabelText("Send message"));

    expect(await screen.findByText("✓ Order verified", {}, { timeout: 3_000 })).toBeInTheDocument();
    expect(await screen.findByText(/Thanks — I found and verified ORD-12345./, {}, { timeout: 3_000 })).toBeInTheDocument();
    expect(screen.queryByText("Ready to connect you with support")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Connect me with support" })).not.toBeInTheDocument();

    await waitFor(() => expect(seen).toHaveLength(1));
    await waitFor(() => expect(exchangedClaims).toEqual([{ token: "portal-claim-token" }]));
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith(`/support/tickets/${responseFixture.ticket_id}`));
    expect(screen.getByText("Secure conversation opened. Your history is staying with this ticket.")).toBeInTheDocument();
    expect(screen.queryByText(/Mina Rahman/)).not.toBeInTheDocument();
    expect(screen.queryByText(/under 2 minutes/)).not.toBeInTheDocument();
    expect(screen.queryByText(/has been assigned/)).not.toBeInTheDocument();
  }, 10_000);

  it("keeps human handoff in the same messenger while secure access is opened", async () => {
    const user = userEvent.setup();
    const seen: unknown[] = [];
    server.use(
      http.post("http://127.0.0.1:8000/support/requests", async ({ request }) => {
        seen.push(await request.json());
        return HttpResponse.json(responseFixture, { status: 201 });
      }),
      http.post("http://127.0.0.1:8000/customer/portal/claims/exchange", () => HttpResponse.json({
        access_token: "customer-access-token",
        expires_in: 3600,
        ticket_id: responseFixture.ticket_id,
        redirect_url: `/support/tickets/${responseFixture.ticket_id}`,
      })),
    );
    server.use(
      http.post("http://127.0.0.1:8000/support/intake/evaluate", async ({ request }) => {
        const body = await request.json() as { email?: string | null };
        if (!body.email) {
          return HttpResponse.json({
            customer_identity: {},
            customer_verification_status: "not_verified",
            email_validation_status: "not_provided",
            order_verification_status: "no_order_candidates",
            alternative_order_evidence: {},
            known_fields: {
              issue_description: "I want to speak to a human.",
              order_number: "ORD-12345",
            },
            missing_fields: ["email", "product_name"],
            verified_fields: {},
            unverified_fields: {},
            verification_attempts: 1,
            next_required_action: "REQUEST_EMAIL_AND_PRODUCT",
            customer_safe_message: "No problem. I can try to locate the purchase another way. Could you share the email used for the order and the product name or model?",
            internal_reason: null,
            order: null,
          }, { status: 200 });
        }
        return HttpResponse.json({
          customer_identity: {
            customer_name: "Amina Rahman",
          },
          customer_verification_status: "customer_matched",
          email_validation_status: "syntax_valid",
          order_verification_status: "ownership_not_verified",
          alternative_order_evidence: {},
          known_fields: {
            issue_description: "I want to speak to a human.",
            order_number: "ORD-12345",
            email: "amina@example.com",
          },
          missing_fields: [],
          verified_fields: {
            email_syntax: true,
            order_number: "ORD-12345",
          },
          unverified_fields: {},
          verification_attempts: 2,
          next_required_action: "HUMAN_HANDOFF",
          customer_safe_message: "I’m bringing in a support teammate.",
          internal_reason: "customer_requested_human",
          order: null,
        }, { status: 200 });
      })
    );

    renderPage();

    await user.type(screen.getByLabelText("Chat message input"), "I want to speak to a human.");
    await user.click(screen.getByLabelText("Send message"));

    expect(await screen.findByText(/No problem. I can try to locate the purchase another way/i)).toBeInTheDocument();
    expect(screen.queryByText("Thanks — I have the issue. What is your order number?")).not.toBeInTheDocument();

    const input = screen.getByLabelText("Chat message input");
    await user.type(input, "amina@example.com");
    await user.click(screen.getByLabelText("Send message"));

    expect(await screen.findByText("SupGent is bringing in a support teammate.", {}, { timeout: 3_000 })).toBeInTheDocument();
    await waitFor(() => expect(seen).toHaveLength(1));
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith(`/support/tickets/${responseFixture.ticket_id}`));
  }, 10_000);

  it("extracts order and email from a natural first message without asking again", async () => {
    const user = userEvent.setup();
    const evaluatePayloads: unknown[] = [];
    server.use(
      http.post("http://127.0.0.1:8000/support/intake/evaluate", async ({ request }) => {
        evaluatePayloads.push(await request.json());
        return HttpResponse.json({
          customer_identity: {
            customer_name: "Customer Eleven",
          },
          customer_verification_status: "customer_matched",
          email_validation_status: "syntax_valid",
          order_verification_status: "order_verified",
          alternative_order_evidence: {},
          known_fields: {
            issue_description: "My order ORD-1011 hasn't arrived. My email is customer-11@example.com.",
            order_number: "ORD-1011",
            email: "customer-11@example.com",
          },
          missing_fields: [],
          verified_fields: {
            email_syntax: true,
            order_id: "22222222-2222-4222-8222-222222222222",
            order_number: "ORD-1011",
          },
          unverified_fields: {},
          verification_attempts: 0,
          next_required_action: "CONFIRM_VERIFIED_ORDER",
          customer_safe_message: "I verified the purchase details.",
          internal_reason: null,
          order: {
            id: "22222222-2222-4222-8222-222222222222",
            order_number: "ORD-1011",
            status: "shipped",
            payment_status: "paid",
            fulfillment_status: "in_transit",
            currency: "USD",
            total_amount: "99.00",
            items: [{
              product_name: "Headphones",
              sku: "SKU-1",
              quantity: 1,
              unit_price: "99.00",
              total_price: "99.00",
            }],
          },
        }, { status: 200 });
      }),
    );

    renderPage();

    await user.type(
      screen.getByLabelText("Chat message input"),
      "My order ORD-1011 hasn't arrived. My email is customer-11@example.com.",
    );
    await user.click(screen.getByLabelText("Send message"));

    expect(await screen.findByText("✓ Order verified", {}, { timeout: 3_000 })).toBeInTheDocument();
    expect(screen.queryByText(/What is your order number/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/What email address/i)).not.toBeInTheDocument();
    expect(evaluatePayloads).toEqual([
      expect.objectContaining({
        issue_description: "My order ORD-1011 hasn't arrived. My email is customer-11@example.com.",
        order_number: "ORD-1011",
        email: "customer-11@example.com",
      }),
    ]);
  }, 10_000);

  it("asks only for missing order information when the first message has only the issue", async () => {
    const user = userEvent.setup();

    renderPage();

    await user.type(screen.getByLabelText("Chat message input"), "My package hasn't arrived.");
    await user.click(screen.getByLabelText("Send message"));

    expect(await screen.findByText("Thanks — I have the issue. What is your order number?")).toBeInTheDocument();
    expect(screen.queryByText(/What email address/i)).not.toBeInTheDocument();
  });

  it("does not treat an invalid order number as verified before asking for alternatives", async () => {
    const user = userEvent.setup();
    const evaluatePayloads: unknown[] = [];
    server.use(
      http.post("http://127.0.0.1:8000/support/intake/evaluate", async ({ request }) => {
        evaluatePayloads.push(await request.json());
        return HttpResponse.json({
          customer_identity: {},
          customer_verification_status: "not_verified",
          email_validation_status: "not_provided",
          order_verification_status: "order_not_found",
          alternative_order_evidence: {},
          known_fields: {
            issue_description: "I want to request a refund for my order.",
            order_number: "FDGDFGG",
          },
          missing_fields: ["email", "product_name"],
          verified_fields: {},
          unverified_fields: {},
          verification_attempts: 1,
          next_required_action: "REQUEST_EMAIL_AND_PRODUCT",
          customer_safe_message: "I couldn’t find an order with that number. No problem — what item did you purchase?",
          internal_reason: "order_number_not_found",
          order: null,
        }, { status: 200 });
      }),
    );

    renderPage();

    await user.click(screen.getByRole("button", { name: "I want to request a refund for my order." }));
    expect(await screen.findByText("Thanks — I have the issue. What is your order number?")).toBeInTheDocument();

    const input = screen.getByLabelText("Chat message input");
    await user.type(input, "fdgdfgg");
    await user.click(screen.getByLabelText("Send message"));

    expect(await screen.findByText(/I couldn’t find an order with that number/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "It was a headset" })).toBeInTheDocument();
    expect(screen.queryByText(/What email address was used for that order/i)).not.toBeInTheDocument();
    expect(screen.queryByText("✓ Order verified")).not.toBeInTheDocument();
    expect(evaluatePayloads).toEqual([
      expect.objectContaining({
        issue_description: "I want to request a refund for my order.",
        order_number: "fdgdfgg",
        email: null,
      }),
    ]);
  });

  it("uses workspace-scoped support intake when a workspace query is present", async () => {
    const user = userEvent.setup();
    const workspaceEvaluatePayloads: unknown[] = [];
    server.use(
      http.post("http://127.0.0.1:8000/support/workspaces/acme/intake/evaluate", async ({ request }) => {
        workspaceEvaluatePayloads.push(await request.json());
        return HttpResponse.json({
          customer_identity: {
            customer_name: "Customer Eleven",
          },
          customer_verification_status: "customer_matched",
          email_validation_status: "syntax_valid",
          order_verification_status: "order_verified",
          alternative_order_evidence: {},
          known_fields: {
            issue_description: "My order ORD-1011 hasn't arrived. My email is customer-11@example.com.",
            order_number: "ORD-1011",
            email: "customer-11@example.com",
          },
          missing_fields: [],
          verified_fields: {
            email_syntax: true,
            order_id: "22222222-2222-4222-8222-222222222222",
            order_number: "ORD-1011",
          },
          unverified_fields: {},
          verification_attempts: 0,
          next_required_action: "CONFIRM_VERIFIED_ORDER",
          customer_safe_message: "I verified the purchase details.",
          internal_reason: null,
          order: {
            id: "22222222-2222-4222-8222-222222222222",
            order_number: "ORD-1011",
            status: "shipped",
            payment_status: "paid",
            fulfillment_status: "in_transit",
            currency: "USD",
            total_amount: "99.00",
            items: [{
              product_name: "Headphones",
              sku: "SKU-1",
              quantity: 1,
              unit_price: "99.00",
              total_price: "99.00",
            }],
          },
        }, { status: 200 });
      }),
    );

    renderPage("?workspace=acme");

    await user.type(
      screen.getByLabelText("Chat message input"),
      "My order ORD-1011 hasn't arrived. My email is customer-11@example.com.",
    );
    await user.click(screen.getByLabelText("Send message"));

    expect(await screen.findByText("✓ Order verified", {}, { timeout: 3_000 })).toBeInTheDocument();
    expect(workspaceEvaluatePayloads).toHaveLength(1);
  }, 10_000);
});
