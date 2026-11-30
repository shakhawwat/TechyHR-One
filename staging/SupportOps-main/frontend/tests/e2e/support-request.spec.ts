import { expect, test } from "@playwright/test";

test("customer can submit a support request conversationally from the public support page", async ({ page }) => {
  const seenHeaders: string[] = [];

  await page.route("**/support/intake/evaluate", async (route) => {
    const payload = route.request().postDataJSON() as {
      email?: string | null;
      order_number?: string | null;
    };

    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        customer_identity: payload.email
          ? { customer_name: "Amina Rahman", email: payload.email }
          : {},
        customer_verification_status: payload.email ? "verified" : "unverified",
        email_validation_status: payload.email ? "valid" : "missing",
        order_verification_status: payload.order_number ? "verified" : "missing",
        alternative_order_evidence: {},
        known_fields: {},
        missing_fields: [],
        verified_fields: payload.email && payload.order_number
          ? { email: payload.email, order_number: payload.order_number }
          : {},
        unverified_fields: {},
        verification_attempts: 1,
        next_required_action: payload.email ? "CONFIRM_VERIFIED_ORDER" : "REQUEST_EMAIL_AND_PRODUCT",
        customer_safe_message: payload.email
          ? "I found that order and verified the email."
          : "Thanks. What email address was used for that order?",
        internal_reason: null,
        order: payload.email
          ? {
              id: "22222222-2222-4222-8222-222222222222",
              order_number: "ORD-DEMO-1001",
              status: "pending",
              payment_status: "payment_pending",
              fulfillment_status: "unfulfilled",
              total_amount: "49.99",
              currency: "USD",
              items: [
                {
                  product_name: "SupportOps Demo Headset",
                  sku: "SUPPORTOPS-HEADSET",
                  quantity: 1,
                  unit_price: "49.99",
                  total_price: "49.99",
                },
              ],
            }
          : null,
      }),
    });
  });

  // Mock support request creation endpoint
  await page.route("**/support/requests", async (route) => {
    const header = route.request().headers()["idempotency-key"];
    if (header) {
      seenHeaders.push(header);
    }

    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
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
      }),
    });
  });

  await page.route("**/customer/portal/claims/exchange", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        access_token: "customer-access-token",
        expires_in: 3600,
        ticket_id: "55555555-5555-4555-8555-555555555555",
        redirect_url: "/support/tickets/55555555-5555-4555-8555-555555555555",
      }),
    });
  });

  await page.route("**/customer/tickets/55555555-5555-4555-8555-555555555555", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        ticket_id: "55555555-5555-4555-8555-555555555555",
        ticket_number: "TKT-7825C2B6AB",
        subject: "SupportOps Demo Headset has not arrived",
        customer_facing_summary: "SupGent is reviewing your verified order context.",
        safe_category_label: "Shipping",
        safe_status_code: "open",
        safe_status_label: "Open",
        created_at: "2026-08-24T12:00:00Z",
        updated_at: "2026-08-24T12:01:00Z",
        conversation_id: "33333333-3333-4333-8333-333333333333",
        can_reply: true,
        reply_block_reason: null,
        handoff_started_at: null,
        assigned_to_id: null,
        assigned_agent_name: null,
        conversation_owner: "ai",
        conversation_runtime_state: "active",
        handoff: null,
        ai_assistance_available: true,
        feedback_state: "not_requested",
        resolution_confirmation_required: false,
        feedback_requested: false,
        has_feedback: false,
      }),
    });
  });

  await page.route("**/customer/tickets/55555555-5555-4555-8555-555555555555/messages", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        conversation_id: "33333333-3333-4333-8333-333333333333",
        messages: [
          {
            message_id: "44444444-4444-4444-8444-444444444444",
            sender_type: "customer",
            sender_user_id: "11111111-1111-4111-8111-111111111111",
            sender_name: "You",
            content: "My SupportOps Demo Headset has not arrived yet. I would like a full replacement.",
            created_at: "2026-08-24T12:00:00Z",
            delivered_at: null,
            read_at: null,
            attachments: [],
          },
        ],
      }),
    });
  });

  await page.route("**/customer/tickets/55555555-5555-4555-8555-555555555555/events", async (route) => {
    await route.fulfill({
      status: 200,
      headers: { "content-type": "text/event-stream" },
      body: "",
    });
  });

  await page.route("**/customer/tickets/55555555-5555-4555-8555-555555555555/**", async (route) => {
    if (route.request().method() === "POST") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ ok: true }),
      });
      return;
    }
    await route.fallback();
  });

  await page.goto("/support");
  
  // Verify initial greeting is visible
  await expect(page.getByText("Hi, I’m SupGent. Tell me what happened and I’ll help from here.")).toBeVisible();

  // Click on the quick reply to trigger the issue description
  await page.getByRole("button", { name: "My SupportOps Demo Headset has not arrived yet. I would like a full replacement." }).click();

  // Wait for the chatbot to ask for order number
  await expect(page.getByText("What is your order number?")).toBeVisible();

  // Enter order number
  await page.getByLabel("Chat message input").fill("ORD-DEMO-1001");
  await page.getByRole("button", { name: "Send message" }).click();

  // Wait for chatbot to ask for email
  await expect(page.getByText("What email address was used for that order?")).toBeVisible();

  // Enter email address
  await page.getByLabel("Chat message input").fill("amina@example.com");
  await page.getByRole("button", { name: "Send message" }).click();

  // Wait for verification and automatic secure conversation continuation.
  await expect(page.getByText("✓ Order verified")).toBeVisible();
  await expect(page.getByText(/ORD-DEMO-1001.*SupportOps Demo Headset/)).toBeVisible();
  await expect(page.getByText("Ready to connect you with support")).not.toBeVisible();
  await expect(page.getByRole("button", { name: "Connect me with support" })).not.toBeVisible();

  // Verify transition uses the secure claim exchange without an exposed claim page.
  await expect(page.getByText("Secure conversation opened. Your history is staying with this ticket.")).toBeVisible();
  await expect(page).toHaveURL(/\/support\/tickets\/55555555-5555-4555-8555-555555555555/);
  await expect(page.getByText("Support Agent Mina Rahman has been assigned.")).not.toBeVisible();
  await expect(page.getByText("Estimated wait: under 2 minutes")).not.toBeVisible();
  await expect(page.getByText("Mina joined the conversation.")).not.toBeVisible();

  expect(seenHeaders).toHaveLength(1);
  expect(seenHeaders[0]).toMatch(
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i,
  );
});
