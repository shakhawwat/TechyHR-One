import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { resolve } from "node:path";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE_URL = process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000";
const BACKEND_ROOT = resolve(process.cwd(), "../backend");
const BACKEND_PYTHON = resolve(BACKEND_ROOT, ".venv/bin/python");
const PASSWORD = "StrongPassword123!";

type UserSeed = {
  id: string;
  email: string;
  full_name: string;
  role: string;
};

type CustomerSeed = {
  id: string;
  user_id: string;
};

type OrderSeed = {
  id: string;
  order_number: string;
};

type SupportRequestSeed = {
  customer_id: string;
  order_id: string | null;
  conversation_id: string;
  message_id: string;
  ticket_id: string;
  ticket_number: string;
  agent_run_id: string | null;
  ticket_status: string;
  workflow_status: string;
  portal_claim_token: string;
  portal_claim_expires_at: string;
  portal_url: string;
};

function uniqueValue(prefix: string) {
  return `${prefix}-${randomUUID()}`;
}

async function assertOk(response: Awaited<ReturnType<APIRequestContext["fetch"]>>, label: string) {
  expect(response.ok(), `${label}: ${response.status()} ${await response.text()}`).toBeTruthy();
}

function seedAdministratorNonHttp(
  overrides: Partial<Pick<UserSeed, "email" | "full_name">> = {},
) {
  const email = overrides.email ?? `${uniqueValue("admin")}@example.com`;
  const fullName = overrides.full_name ?? "Portal Admin";
  const script = `
import asyncio
import json
from app.core.database import AsyncSessionLocal, engine
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.user import UserService

async def main():
    async with AsyncSessionLocal() as session:
        user = await UserService(session).create_user(
            UserCreate(
                email=${JSON.stringify(email)},
                password=${JSON.stringify(PASSWORD)},
                full_name=${JSON.stringify(fullName)},
                role=UserRole.ADMINISTRATOR,
            )
        )
        print(json.dumps({
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role.value,
        }))
    await engine.dispose()

asyncio.run(main())
`;
  const output = execFileSync(BACKEND_PYTHON, ["-c", script], {
    cwd: BACKEND_ROOT,
    env: {
      ...process.env,
      DEBUG: "false",
      ENVIRONMENT: "test",
    },
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
  const jsonLine = output
    .trim()
    .split(/\r?\n/)
    .findLast((line) => line.trim().startsWith("{"));
  expect(jsonLine, `seed admin output did not include JSON: ${output}`).toBeTruthy();
  return JSON.parse(jsonLine!) as UserSeed;
}

async function createUserAsAdmin(
  request: APIRequestContext,
  adminToken: string,
  role: string,
  overrides: Partial<Pick<UserSeed, "email" | "full_name">> = {},
) {
  const response = await request.post(`${API_BASE_URL}/users`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      email: overrides.email ?? `${uniqueValue(role)}@example.com`,
      password: PASSWORD,
      full_name: overrides.full_name ?? `${role} user`,
      role,
    },
  });
  await assertOk(response, `create ${role}`);
  return response.json() as Promise<UserSeed>;
}

async function login(request: APIRequestContext, email: string) {
  const response = await request.post(`${API_BASE_URL}/auth/login`, {
    form: {
      username: email,
      password: PASSWORD,
    },
  });
  await assertOk(response, `login ${email}`);
  const payload = (await response.json()) as { access_token: string };
  return payload.access_token;
}

async function resolveStaffWorkspace(
  request: APIRequestContext,
  token: string,
) {
  const response = await request.get(`${API_BASE_URL}/auth/tenant-memberships`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  await assertOk(response, "list staff tenant memberships");
  const handoff = (await response.json()) as {
    memberships: Array<{ tenant_id: string; tenant_slug: string; role: string }>;
    default_tenant_id?: string | null;
  };
  const staffMemberships = handoff.memberships.filter((membership) => membership.role !== "customer");
  expect(staffMemberships, "staff user should have a tenant membership").not.toHaveLength(0);
  const membership = staffMemberships.find(
    (candidate) => candidate.tenant_id === handoff.default_tenant_id,
  ) ?? staffMemberships[0]!;
  return {
    tenantId: membership.tenant_id,
    tenantSlug: membership.tenant_slug,
  };
}

async function createCustomer(
  request: APIRequestContext,
  adminToken: string,
  userId: string,
) {
  const response = await request.post(`${API_BASE_URL}/customers`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      user_id: userId,
      external_customer_id: uniqueValue("EXT"),
      metadata_json: {},
    },
  });
  await assertOk(response, "create customer");
  return response.json() as Promise<CustomerSeed>;
}

async function createOrder(
  request: APIRequestContext,
  adminToken: string,
  customerId: string,
) {
  const response = await request.post(`${API_BASE_URL}/orders`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      customer_id: customerId,
      order_number: uniqueValue("ORD"),
      tracking_number: uniqueValue("TRK"),
      currency: "USD",
      shipping_amount: "5.00",
      tax_amount: "2.00",
      items: [
        {
          product_id: randomUUID(),
          product_name: "SupportOps Demo Headset",
          sku: "SUPPORTOPS-HEADSET",
          quantity: 1,
          unit_price: "49.99",
        },
      ],
    },
  });
  await assertOk(response, "create order");
  return response.json() as Promise<OrderSeed>;
}

async function submitSupportRequest(
  request: APIRequestContext,
  payload: {
    customer_email: string;
    customer_name: string;
    order_number: string;
    subject: string;
    category?: string;
    message: string;
  },
) {
  const response = await request.post(`${API_BASE_URL}/support/requests`, {
    headers: { "Idempotency-Key": uniqueValue("req") },
    data: {
      ...payload,
      category: payload.category ?? "shipping",
      channel: "web",
    },
  });
  await assertOk(response, "submit support request");
  return response.json() as Promise<SupportRequestSeed>;
}

async function seedSupportRequest(
  request: APIRequestContext,
  adminToken: string,
  options: {
    subject?: string;
    message?: string;
    customerName?: string;
    category?: string;
  } = {},
) {
  const customerName = options.customerName ?? "Portal Customer";
  const customerUser = await createUserAsAdmin(request, adminToken, "customer", {
    email: `${uniqueValue("customer")}@example.com`,
    full_name: customerName,
  });
  const customer = await createCustomer(request, adminToken, customerUser.id);
  const order = await createOrder(request, adminToken, customer.id);
  const supportRequest = await submitSupportRequest(request, {
    customer_email: customerUser.email,
    customer_name: customerName,
    order_number: order.order_number,
    subject: options.subject ?? uniqueValue("Customer Portal Ticket"),
    category: options.category,
    message: options.message ?? "Please help with this support request.",
  });
  return { customerUser, customer, order, supportRequest };
}

async function assignTicket(
  request: APIRequestContext,
  adminToken: string,
  ticketId: string,
  agentUserId: string,
) {
  const response = await request.patch(`${API_BASE_URL}/tickets/${ticketId}`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: { assigned_to_id: agentUserId },
  });
  await assertOk(response, "assign ticket");
}

async function ensureQueue(request: APIRequestContext, adminToken: string) {
  const name = "general_support";
  const listResponse = await request.get(`${API_BASE_URL}/assignments/queues`, {
    headers: { Authorization: `Bearer ${adminToken}` },
  });
  await assertOk(listResponse, "list assignment queues");
  const queues = (await listResponse.json()) as Array<{ id: string; name: string }>;
  const existing = queues.find((queue) => queue.name === name);
  if (existing) {
    return existing;
  }

  const response = await request.post(`${API_BASE_URL}/assignments/queues`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      name,
      display_name: "E2E Customer Portal Queue",
      description: "Queue created by customer-agent E2E verification.",
      max_active_assignments_per_agent: 10,
    },
  });
  await assertOk(response, "create assignment queue");
  return response.json() as Promise<{ id: string }>;
}

async function createAgentProfile(
  request: APIRequestContext,
  adminToken: string,
  agentUserId: string,
  queueId: string,
) {
  const profileResponse = await request.post(`${API_BASE_URL}/assignments/agents`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      user_id: agentUserId,
      availability_status: "available",
      is_assignable: true,
      max_active_assignments: 10,
    },
  });
  await assertOk(profileResponse, "create agent profile");
  const profile = (await profileResponse.json()) as { id: string };

  const membershipResponse = await request.post(
    `${API_BASE_URL}/assignments/agents/${profile.id}/queues`,
    {
      headers: { Authorization: `Bearer ${adminToken}` },
      data: {
        queue_id: queueId,
        skill_level: "standard",
        is_active: true,
      },
    },
  );
  await assertOk(membershipResponse, "create queue membership");
  return profile;
}

async function manuallyAssignTicket(
  request: APIRequestContext,
  adminToken: string,
  ticketId: string,
  queueId: string,
  agentProfileId: string,
) {
  const response = await request.post(`${API_BASE_URL}/assignments/tickets/${ticketId}/manual-assign`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      queue_id: queueId,
      agent_profile_id: agentProfileId,
      reason: "Customer portal E2E setup.",
      override_membership: false,
      override_capacity: true,
    },
  });
  await assertOk(response, "manual assign ticket");
}

async function triageTicket(
  request: APIRequestContext,
  adminToken: string,
  ticketId: string,
) {
  const response = await request.post(`${API_BASE_URL}/tickets/${ticketId}/triage`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {},
  });
  await assertOk(response, "triage ticket");
}

async function startWork(
  request: APIRequestContext,
  agentToken: string,
  ticketId: string,
) {
  const response = await request.post(`${API_BASE_URL}/tickets/${ticketId}/start-work`, {
    headers: { Authorization: `Bearer ${agentToken}` },
    data: {},
  });
  await assertOk(response, "start work");
}

async function resolveTicket(
  request: APIRequestContext,
  actorToken: string,
  ticketId: string,
) {
  const response = await request.post(`${API_BASE_URL}/tickets/${ticketId}/resolve`, {
    headers: { Authorization: `Bearer ${actorToken}` },
    data: {
      resolution_code: "answered",
      resolution_summary: "Customer received the requested response.",
    },
  });
  await assertOk(response, "resolve ticket");
}

async function closeTicket(
  request: APIRequestContext,
  actorToken: string,
  ticketId: string,
) {
  const response = await request.post(`${API_BASE_URL}/tickets/${ticketId}/close`, {
    headers: { Authorization: `Bearer ${actorToken}` },
    data: {
      closure_reason: "resolved_confirmed",
    },
  });
  await assertOk(response, "close ticket");
}

async function createStaffOnlyMessage(
  request: APIRequestContext,
  adminToken: string,
  conversationId: string,
  content: string,
) {
  const response = await request.post(`${API_BASE_URL}/messages`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      conversation_id: conversationId,
      sender_type: "system",
      visibility: "staff_only",
      content,
      model_generated: false,
      message_metadata: {
        source: "playwright",
        internal: true,
      },
    },
  });
  await assertOk(response, "create staff-only message");
}

function expireClaimToken(token: string) {
  const script = `
from datetime import datetime, timedelta, timezone
import asyncio
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.models.customer_portal_claim import CustomerPortalClaim
from app.services.customer_portal_claim import CustomerPortalClaimService

async def main():
    token = ${JSON.stringify(token)}
    async with AsyncSessionLocal() as session:
        service = CustomerPortalClaimService(session)
        token_hash = service._hash_token(token)
        result = await session.execute(
            select(CustomerPortalClaim).where(CustomerPortalClaim.token_hash == token_hash)
        )
        claim = result.scalar_one()
        claim.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        await session.commit()

asyncio.run(main())
`;

  execFileSync(BACKEND_PYTHON, ["-c", script], {
    cwd: BACKEND_ROOT,
    env: {
      ...process.env,
      DEBUG: "false",
      ENVIRONMENT: "test",
    },
    stdio: "pipe",
  });
}

function installConsoleCapture(page: Page) {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") {
      errors.push(message.text());
    }
  });
  page.on("pageerror", (error) => {
    errors.push(error.message);
  });
  return errors;
}

async function expectNoConsoleErrors(errors: string[], allowed: RegExp[] = []) {
  const unexpected = errors.filter(
    (error) => !allowed.some((pattern) => pattern.test(error)),
  );
  expect(
    unexpected,
    `Unexpected browser console errors:\n${unexpected.join("\n")}`,
  ).toEqual([]);
}

function expectedLandingPattern(role: "support_agent" | "supervisor" | "administrator") {
  if (role === "support_agent") return /\/dashboard\/tickets(?:\?.*)?$/;
  return /\/dashboard$/;
}

async function loginAgent(
  page: Page,
  request: APIRequestContext,
  email: string,
  role: "support_agent" | "supervisor" | "administrator" = "support_agent",
) {
  const token = await login(request, email);
  const workspace = await resolveStaffWorkspace(request, token);

  await page.addInitScript(
    ({ staffToken, activeTenantId }) => {
      window.localStorage.setItem("supportops.staff.session", staffToken);
      window.localStorage.setItem("supportops.active.tenant.id", activeTenantId);
    },
    { staffToken: token, activeTenantId: workspace.tenantId },
  );
  await page.goto(role === "support_agent" ? "/dashboard/tickets" : "/dashboard");
  await expect(page).toHaveURL(expectedLandingPattern(role));
}

test.describe("Customer and agent portal conversation flow", () => {
  test.setTimeout(180_000);

  test("Scenario A: complete bidirectional conversation stays on one ticket and one conversation", async ({
    browser,
    page,
    request,
  }) => {
    const customerErrors = installConsoleCapture(page);
    const adminUser = seedAdministratorNonHttp({
      email: `${uniqueValue("admin")}@example.com`,
      full_name: "Portal Admin",
    });
    const adminToken = await login(request, adminUser.email);
    const workspace = await resolveStaffWorkspace(request, adminToken);
    const customerUser = await createUserAsAdmin(request, adminToken, "customer", {
      email: `${uniqueValue("customer")}@example.com`,
      full_name: "Amina Rahman",
    });
    const customer = await createCustomer(request, adminToken, customerUser.id);
    const order = await createOrder(request, adminToken, customer.id);
    const messageReference = randomUUID().replace(/[^a-f]/g, "").slice(0, 8);
    const initialMessage = `[Ref: ${messageReference}] My headset arrived damaged. Please help with a replacement.`;

    await page.goto(`/support?workspace=${workspace.tenantSlug}`);
    await expect(page.getByText("Hi, I’m SupGent. Tell me what happened and I’ll help from here.")).toBeVisible();

    await page.getByLabel("Chat message input").fill(initialMessage);
    await page.getByRole("button", { name: "Send message" }).click();

    await expect(page.getByText("What is your order number?")).toBeVisible();
    await page.getByLabel("Chat message input").fill(order.order_number);
    await page.getByRole("button", { name: "Send message" }).click();

    await expect(page.getByText("What email address was used for that order?")).toBeVisible();
    const supportResponsePromise = page.waitForResponse(
      (response) =>
        response.url().includes("/support/")
        && response.url().endsWith("/requests")
        && response.request().method() === "POST",
    );
    await page.getByLabel("Chat message input").fill(customerUser.email);
    await page.getByRole("button", { name: "Send message" }).click();

    await expect(page.getByText(`Thanks — I found and verified ${order.order_number}. I’ll keep helping from here.`)).toBeVisible();
    await expect(page.getByText(order.order_number).last()).toBeVisible();
    await expect(page.getByRole("button", { name: "Connect me with support" })).not.toBeVisible();
    const supportResponse = await supportResponsePromise;
    const supportRequest = (await supportResponse.json()) as SupportRequestSeed;

    expect(supportRequest.ticket_id).toBeTruthy();
    expect(supportRequest.conversation_id).toBeTruthy();
    expect(supportRequest.ticket_number).toMatch(/^TKT-/);

    await expect(page.getByText("Secure conversation opened. Your history is staying with this ticket.")).toBeVisible();
    await expect(page.getByText("Mina joined the conversation.")).not.toBeVisible();

    const claimExchangePromise = page.waitForResponse(
      (response) =>
        response.url().includes("/customer/portal/claims/exchange")
        && response.request().method() === "POST",
    );
    const customerEventsPromise = page.waitForResponse(
      (response) =>
        response.url().includes(`/customer/tickets/${supportRequest.ticket_id}/events`)
        && response.request().method() === "GET",
    );
    const claimExchange = await claimExchangePromise;
    expect(claimExchange.ok()).toBeTruthy();
    await expect(page).toHaveURL(`/support/tickets/${supportRequest.ticket_id}`);
    const customerEvents = await customerEventsPromise;
    expect(customerEvents.ok()).toBeTruthy();
    await expect(page.getByRole("heading", { name: supportRequest.ticket_number })).toBeVisible();
    await expect(page.getByText(initialMessage)).toBeVisible();
    await expect(page.getByText("Waiting for a support specialist")).toBeVisible();
    await expect(page.getByText("We’ll show assignment details here when a specialist is assigned.")).toBeVisible();

    const agentUser = await createUserAsAdmin(request, adminToken, "support_agent", {
      email: `${uniqueValue("agent")}@example.com`,
      full_name: "Support Agent Mina",
    });
    await assignTicket(request, adminToken, supportRequest.ticket_id, agentUser.id);
    const agentReply = "Thanks for the details. I have added your message to this ticket so our support team can continue from here.";

    const agentContext = await browser.newContext();
    const agentPage = await agentContext.newPage();
    const agentErrors = installConsoleCapture(agentPage);

    await loginAgent(agentPage, request, agentUser.email);
    await agentPage.goto("/dashboard/tickets");
    const ticketRow = agentPage.locator("tbody tr", { hasText: supportRequest.ticket_number });
    await expect(ticketRow).toContainText("Customer waiting");
    await expect(ticketRow).toContainText(messageReference);

    const staffEventsPromise = agentPage.waitForResponse(
      (response) =>
        response.url().includes(`/staff/tickets/${supportRequest.ticket_id}/events`)
        && response.request().method() === "GET",
    );
    await agentPage.goto(`/dashboard/tickets/${supportRequest.ticket_id}/workspace`);
    const staffEvents = await staffEventsPromise;
    expect(staffEvents.ok()).toBeTruthy();
    await expect(agentPage.getByText(initialMessage, { exact: true })).toBeVisible();
    await expect(agentPage.getByText("Customer online")).toBeVisible({ timeout: 30_000 });
    await page.reload();
    await expect(page.getByText("Support Agent Mina").first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("Online").first()).toBeVisible({ timeout: 30_000 });

    await page.getByLabel("Send a follow-up").fill("Typing preview before send");
    await expect(agentPage.getByText("Customer is typing…")).toBeVisible({ timeout: 10_000 });
    await page.getByLabel("Send a follow-up").fill("");

    const composer = agentPage.getByPlaceholder("Type a response to the customer...");
    await composer.fill(`${agentReply} `);
    await expect(page.getByText("Support is typing…")).toBeVisible({ timeout: 10_000 });
    await composer.fill(agentReply);

    const sendResponsePromise = agentPage.waitForResponse(
      (response) =>
        response.url().includes("/response-drafts/")
        && response.url().includes("/send")
        && response.request().method() === "POST",
    );
    await expect(agentPage.getByRole("button", { name: "Send to Customer" })).toBeEnabled();
    await composer.press("Enter");
    const sendResponse = await sendResponsePromise;
    expect(sendResponse.ok()).toBeTruthy();
    const sentMessage = (await sendResponse.json()) as { message_id: string };

    await expect(page.getByText(agentReply)).toBeVisible({ timeout: 5_000 });
    await page.bringToFront();
    await page.evaluate(
      async ({ apiBaseUrl, ticketId, messageId }) => {
        const token = window.localStorage.getItem("supportops.customer.session");
        const res = await fetch(`${apiBaseUrl}/customer/tickets/${ticketId}/messages/${messageId}/read`, {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: "{}",
        });
        if (!res.ok) {
          throw new Error(`Failed to mark read: ${res.status} ${await res.text()}`);
        }
      },
      {
        apiBaseUrl: API_BASE_URL,
        ticketId: supportRequest.ticket_id,
        messageId: sentMessage.message_id,
      },
    );
    await agentPage.bringToFront();
    await agentPage.goto(`/dashboard/tickets/${supportRequest.ticket_id}/workspace`);

    await expect
      .poll(async () => {
        return agentPage.getByText("Seen", { exact: false }).count();
      }, { timeout: 25_000 })
      .toBeGreaterThan(0);

    const followUpMessage = "Thank you. Can you also confirm the delivery estimate?";
    const followUpResponsePromise = page.waitForResponse(
      (response) =>
        response.url().endsWith(`/customer/tickets/${supportRequest.ticket_id}/messages`)
        && response.request().method() === "POST",
    );
    await page.getByLabel("Send a follow-up").fill(followUpMessage);
    await page.getByRole("button", { name: "Send follow-up" }).click();
    const followUpResponse = await followUpResponsePromise;
    expect(followUpResponse.ok()).toBeTruthy();
    const followUpPayload = await followUpResponse.json();
    expect(followUpPayload.ticket_id).toBe(supportRequest.ticket_id);
    expect(followUpPayload.conversation_id).toBe(supportRequest.conversation_id);
    await expect(page.getByText(/Sent|Delivered|Seen/).last()).toBeVisible();

    await expect
      .poll(async () => {
        await agentPage.goto("/dashboard/tickets");
        return ticketRow.textContent();
      })
      .toContain("Customer waiting");
    await expect(ticketRow).toContainText(followUpMessage);

    await agentPage.goto(`/dashboard/tickets/${supportRequest.ticket_id}/workspace`);
    await expect(agentPage.getByText(followUpMessage, { exact: true })).toBeVisible();
    await expect(page.getByText("Seen").last()).toBeVisible({ timeout: 10_000 });

    const ticketListResponse = await request.get(`${API_BASE_URL}/tickets`, {
      headers: { Authorization: `Bearer ${adminToken}` },
      params: { page_size: "100" },
    });
    await assertOk(ticketListResponse, "list staff tickets");
    const ticketList = (await ticketListResponse.json()) as {
      items: Array<{ id: string; subject: string; needs_agent_response: boolean }>;
    };
    const matchingTickets = ticketList.items.filter((item) => item.subject.includes(messageReference));
    expect(matchingTickets).toHaveLength(1);
    expect(matchingTickets[0]?.id).toBe(supportRequest.ticket_id);
    expect(matchingTickets[0]?.needs_agent_response).toBe(true);

    const customerMessagesResponse = await request.get(
      `${API_BASE_URL}/customer/tickets/${supportRequest.ticket_id}/messages`,
      {
        headers: {
          Authorization: `Bearer ${await page.evaluate(() => window.localStorage.getItem("supportops.customer.session") ?? "")}`,
        },
      },
    );
    await assertOk(customerMessagesResponse, "list customer-visible messages");
    const customerMessages = (await customerMessagesResponse.json()) as {
      conversation_id: string;
      messages: Array<{ content: string; sender_type: string }>;
    };
    expect(customerMessages.conversation_id).toBe(supportRequest.conversation_id);
    const messageContents = customerMessages.messages.map((message) => message.content);
    expect(messageContents).toContain(initialMessage);
    expect(messageContents).toContain(agentReply);
    expect(messageContents).toContain(followUpMessage);
    expect(customerMessages.messages.some((message) => message.sender_type === "support_agent" && message.content === agentReply)).toBeTruthy();

    await expectNoConsoleErrors(customerErrors, [/status of 403/]);
    await expectNoConsoleErrors(agentErrors, [/status of 403/]);
    await agentContext.close();
  });

  test("Scenario B: invalid claim shows safe error and no session is created", async ({ page }) => {
    const errors = installConsoleCapture(page);
    await page.goto("/support/claim?token=invalid-claim-token");
    await expect(page.getByText("This secure link is invalid or no longer available.")).toBeVisible();
    await expect(page).toHaveURL(/\/support\/claim\?token=invalid-claim-token$/);
    await expect(page.locator("body")).not.toContainText("Traceback");
    expect(await page.evaluate(() => window.localStorage.getItem("supportops.customer.session"))).toBeNull();
    await expectNoConsoleErrors(errors, [/Failed to load resource: the server responded with a status of 422/]);
  });

  test("Scenario C: expired claim is rejected safely", async ({ page, request }) => {
    const errors = installConsoleCapture(page);
    const adminUser = seedAdministratorNonHttp();
    const adminToken = await login(request, adminUser.email);
    const seeded = await seedSupportRequest(request, adminToken, {
      subject: uniqueValue("Expired claim ticket"),
      message: "This claim should expire before exchange.",
    });

    expireClaimToken(seeded.supportRequest.portal_claim_token);

    await page.goto(seeded.supportRequest.portal_url);
    await expect(page.getByText("This secure link has expired. Submit a new support request if you need a fresh access link.")).toBeVisible();
    expect(await page.evaluate(() => window.localStorage.getItem("supportops.customer.session"))).toBeNull();
    await expectNoConsoleErrors(errors, [/Failed to load resource: the server responded with a status of 410/]);
  });

  test("Scenario D: used claim is rejected on second exchange while first session stays valid", async ({
    browser,
    page,
    request,
  }) => {
    const customerErrors = installConsoleCapture(page);
    const adminUser = seedAdministratorNonHttp();
    const adminToken = await login(request, adminUser.email);
    const seeded = await seedSupportRequest(request, adminToken, {
      subject: uniqueValue("Used claim ticket"),
      message: "Use the claim once and reject it the second time.",
    });

    await page.goto(seeded.supportRequest.portal_url);
    await expect(page).toHaveURL(`/support/tickets/${seeded.supportRequest.ticket_id}`);
    await expect(page.getByRole("heading", { name: seeded.supportRequest.ticket_number })).toBeVisible();

    const secondContext = await browser.newContext();
    const secondPage = await secondContext.newPage();
    const secondErrors = installConsoleCapture(secondPage);
    await secondPage.goto(seeded.supportRequest.portal_url);
    await expect(secondPage.getByText("This secure link has already been used. Open the latest link from your request confirmation or submit a new support request.")).toBeVisible();

    await page.goto("/support/tickets");
    await expect(page.getByRole("heading", { name: "Your support tickets" })).toBeVisible();
    await expect(page.getByText(seeded.supportRequest.ticket_number)).toBeVisible();

    await expectNoConsoleErrors(customerErrors);
    await expectNoConsoleErrors(secondErrors, [/Failed to load resource: the server responded with a status of 409/]);
    await secondContext.close();
  });

  test("Scenario E: one customer cannot open another customer's ticket", async ({ page, request }) => {
    const errors = installConsoleCapture(page);
    const adminUser = seedAdministratorNonHttp();
    const adminToken = await login(request, adminUser.email);
    const customerA = await seedSupportRequest(request, adminToken, {
      subject: uniqueValue("Customer A ticket"),
      message: "Customer A request.",
    });
    const customerB = await seedSupportRequest(request, adminToken, {
      subject: uniqueValue("Customer B ticket"),
      message: "Customer B request.",
    });

    await page.goto(customerA.supportRequest.portal_url);
    await expect(page).toHaveURL(`/support/tickets/${customerA.supportRequest.ticket_id}`);

    await page.goto(`/support/tickets/${customerB.supportRequest.ticket_id}`);
    await expect(page.getByText("We couldn't load this ticket right now.")).toBeVisible();
    await expect(page.locator("body")).not.toContainText(customerB.supportRequest.ticket_number);
    await expect(page.locator("body")).not.toContainText("Customer B request.");

    await expectNoConsoleErrors(errors, [/Failed to load resource: the server responded with a status of 404/]);
  });

  test("Scenario F: customer sees only customer-visible messages", async ({ page, request }) => {
    const errors = installConsoleCapture(page);
    const adminUser = seedAdministratorNonHttp();
    const adminToken = await login(request, adminUser.email);
    const seeded = await seedSupportRequest(request, adminToken, {
      subject: uniqueValue("Visibility ticket"),
      message: "Show only visible customer messages.",
    });

    await createStaffOnlyMessage(
      request,
      adminToken,
      seeded.supportRequest.conversation_id,
      "Internal-only triage memo.",
    );

    await page.goto(seeded.supportRequest.portal_url);
    await expect(page).toHaveURL(`/support/tickets/${seeded.supportRequest.ticket_id}`);
    await expect(page.getByText("Show only visible customer messages.")).toBeVisible();
    await expect(page.locator("body")).not.toContainText("Internal-only triage memo.");
    await expect(page.locator("body")).not.toContainText("message_metadata");
    await expect(page.locator("body")).not.toContainText("Internal notes");
    await expect(page.locator("body")).not.toContainText("Approval");

    const articles = page.locator("article");
    await expect(articles).toHaveCount(1);
    await expectNoConsoleErrors(errors);
  });

  test("Scenario G: follow-up on a resolved ticket reopens it for the agent", async ({
    page,
    request,
  }) => {
    const errors = installConsoleCapture(page);
    const adminUser = seedAdministratorNonHttp();
    const adminToken = await login(request, adminUser.email);
    const seeded = await seedSupportRequest(request, adminToken, {
      subject: uniqueValue("Resolved ticket"),
      message: "Resolve this one before the follow-up.",
    });
    const agentUser = await createUserAsAdmin(request, adminToken, "support_agent");
    await triageTicket(request, adminToken, seeded.supportRequest.ticket_id);
    const queue = await ensureQueue(request, adminToken);
    const profile = await createAgentProfile(request, adminToken, agentUser.id, queue.id);
    await manuallyAssignTicket(request, adminToken, seeded.supportRequest.ticket_id, queue.id, profile.id);
    const agentToken = await login(request, agentUser.email);
    await startWork(request, agentToken, seeded.supportRequest.ticket_id);
    await resolveTicket(request, agentToken, seeded.supportRequest.ticket_id);

    await page.goto(seeded.supportRequest.portal_url);
    await expect(page).toHaveURL(`/support/tickets/${seeded.supportRequest.ticket_id}`);
    await expect(page.getByText("Resolution proposed", { exact: true })).toBeVisible();

    const followUpResponsePromise = page.waitForResponse(
      (response) =>
        response.url().endsWith(`/customer/tickets/${seeded.supportRequest.ticket_id}/messages`)
        && response.request().method() === "POST",
    );
    await page.getByLabel("Send a follow-up").fill("I still need help even though this looked resolved.");
    await page.getByRole("button", { name: "Send follow-up" }).click();
    const followUpResponse = await followUpResponsePromise;
    expect(followUpResponse.ok()).toBeTruthy();
    const followUpPayload = await followUpResponse.json();
    expect(followUpPayload.safe_status_code).toBe("in_progress");

    const agentTicketList = await request.get(`${API_BASE_URL}/tickets`, {
      headers: { Authorization: `Bearer ${agentToken}` },
      params: { page_size: "100" },
    });
    await assertOk(agentTicketList, "list agent tickets");
    const ticketList = (await agentTicketList.json()) as {
      items: Array<{ id: string; needs_agent_response: boolean; status: string }>;
    };
    const reopened = ticketList.items.find((item) => item.id === seeded.supportRequest.ticket_id);
    expect(reopened?.needs_agent_response).toBe(true);
    expect(reopened?.status).toBe("in_progress");

    await expectNoConsoleErrors(errors);
  });

  test("Scenario H: a closed ticket disables follow-up and rejects POST attempts", async ({
    page,
    request,
  }) => {
    const errors = installConsoleCapture(page);
    const adminUser = seedAdministratorNonHttp();
    const adminToken = await login(request, adminUser.email);
    const seeded = await seedSupportRequest(request, adminToken, {
      subject: uniqueValue("Closed ticket"),
      message: "Close this one fully.",
    });
    const agentUser = await createUserAsAdmin(request, adminToken, "support_agent");
    await triageTicket(request, adminToken, seeded.supportRequest.ticket_id);
    const queue = await ensureQueue(request, adminToken);
    const profile = await createAgentProfile(request, adminToken, agentUser.id, queue.id);
    await manuallyAssignTicket(request, adminToken, seeded.supportRequest.ticket_id, queue.id, profile.id);
    const agentToken = await login(request, agentUser.email);
    await startWork(request, agentToken, seeded.supportRequest.ticket_id);
    await resolveTicket(request, agentToken, seeded.supportRequest.ticket_id);
    await closeTicket(request, adminToken, seeded.supportRequest.ticket_id);

    await page.goto(seeded.supportRequest.portal_url);
    await expect(page).toHaveURL(`/support/tickets/${seeded.supportRequest.ticket_id}`);
    await expect(page.getByText("This ticket is closed and can no longer receive replies.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Send follow-up" })).toBeDisabled();
    const accessToken = await page.evaluate(() => window.localStorage.getItem("supportops.customer.session") ?? "");
    expect(accessToken).toBeTruthy();

    const followUpResponse = await request.post(
      `${API_BASE_URL}/customer/tickets/${seeded.supportRequest.ticket_id}/messages`,
      {
        headers: { Authorization: `Bearer ${accessToken}` },
        data: {
          content: "Please reopen this ticket.",
          idempotency_key: uniqueValue("closed-followup"),
        },
      },
    );
    expect(followUpResponse.status()).toBe(409);
    expect(await followUpResponse.text()).toContain("This ticket is closed and can no longer receive replies.");

    await expectNoConsoleErrors(errors);
  });

  test("Scenario I: customer conversational chatbot support intake flow", async ({
    page,
    request,
  }) => {
    const errors = installConsoleCapture(page);
    const adminUser = seedAdministratorNonHttp();
    const adminToken = await login(request, adminUser.email);

    // Create a real customer user and order
    const customerEmail = `${uniqueValue("cust-email")}@example.com`;
    const customerUser = await createUserAsAdmin(request, adminToken, "customer", {
      email: customerEmail,
      full_name: "Chatbot Test Customer",
    });
    const customer = await createCustomer(request, adminToken, customerUser.id);
    const order = await createOrder(request, adminToken, customer.id);

    // Navigate to /support
    await page.goto("/support");
    await expect(page.getByText("Hi, I’m SupGent. Tell me what happened and I’ll help from here.")).toBeVisible();

    // Click quick reply "My SupportOps Demo Headset has not arrived yet. I would like a full replacement."
    await page.getByRole("button", { name: "My SupportOps Demo Headset has not arrived yet. I would like a full replacement." }).click();

    // Chatbot asks for order number
    await expect(page.getByText("What is your order number?")).toBeVisible();
    const chatInput = page.getByLabel("Chat message input");
    await chatInput.fill(order.order_number);
    await page.getByRole("button", { name: "Send message" }).click();

    // Chatbot asks for email
    await expect(page.getByText("What email address was used for that order?")).toBeVisible();
    const supportResponsePromise = page.waitForResponse(
      (response) =>
        response.url().includes("/support/")
        && response.url().endsWith("/requests")
        && response.request().method() === "POST",
    );
    await chatInput.fill(customerEmail);
    await page.getByRole("button", { name: "Send message" }).click();

    // Chatbot verifies order and automatically opens the secure conversation.
    await expect(page.getByText("✓ Order verified")).toBeVisible();
    await expect(page.getByText("Ready to connect you with support")).not.toBeVisible();
    await expect(page.getByRole("button", { name: "Connect me with support" })).not.toBeVisible();
    await supportResponsePromise;
    await expect(page.getByText("Secure conversation opened. Your history is staying with this ticket.")).toBeVisible();
    await expect(page.getByText("Mina joined the conversation.")).not.toBeVisible();

    // Verify redirected page loads correctly after the authoritative portal handoff.
    await expect(page).toHaveURL(/\/support\/tickets\/[0-9a-f-]+/);
    await expect(page.getByRole("heading", { name: "TKT-" })).toBeVisible();

    await expectNoConsoleErrors(errors);
  });
});
