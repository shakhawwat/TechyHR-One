import { expect, test } from "@playwright/test";

const runId = "550e8400-e29b-41d4-a716-446655440000";
const ticketId = "661f9511-f30c-52e5-b827-557766551111";
const tenantId = "77777777-7777-4777-8777-777777777777";
const membershipId = "88888888-8888-4888-8888-888888888888";
const apiBaseUrl = process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000";

test("agent-run navigation uses run UUID and keeps ticket number display-only", async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("supportops.staff.session", "test-token");
    window.localStorage.setItem("supportops.active.tenant.id", "77777777-7777-4777-8777-777777777777");
  });

  await page.route(`${apiBaseUrl}/auth/me`, async (route) => {
    await route.fulfill({
      json: {
        user: {
          id: "33333333-3333-4333-8333-333333333333",
          email: "supervisor@example.com",
          full_name: "Supervisor User",
          role: "supervisor",
          is_active: true,
          created_at: "2026-07-17T10:00:00Z",
          updated_at: "2026-07-17T10:00:00Z",
        },
      },
    });
  });
  await page.route(`${apiBaseUrl}/auth/tenant-memberships`, async (route) => {
    await route.fulfill({
      json: {
        memberships: [
          {
            tenant_id: tenantId,
            tenant_slug: "e2e-workspace",
            tenant_status: "active",
            membership_id: membershipId,
            role: "supervisor",
            permissions: [],
          },
        ],
        membership_count: 1,
        default_tenant_id: tenantId,
        requires_selection: false,
        no_workspace: false,
      },
    });
  });
  await page.route(`${apiBaseUrl}/auth/tenant-context`, async (route) => {
    await route.fulfill({
      json: {
        user_id: "33333333-3333-4333-8333-333333333333",
        tenant_id: tenantId,
        tenant_slug: "e2e-workspace",
        tenant_status: "active",
        membership_id: membershipId,
        role: "supervisor",
        permissions: [],
      },
    });
  });
  await page.route(`${apiBaseUrl}/notifications/unread-count`, async (route) => {
    await route.fulfill({ json: { unread_count: 0 } });
  });
  await page.route(`${apiBaseUrl}/agent-runs**`, async (route) => {
    await route.fulfill({
      json: {
        items: [
          {
            id: runId,
            created_at: "2026-07-17T10:00:00Z",
            updated_at: "2026-07-17T10:00:00Z",
            ticket_id: ticketId,
            ticket_number: "T-10001",
            ticket_subject: "Ticket number should not be a route id",
            customer_id: "771f9511-f30c-52e5-b827-557766552222",
            customer_name: "Mina Customer",
            status: "completed",
            intent: "refund_request",
            risk_level: "high",
            requires_approval: false,
            approval_status: null,
            step_count: 0,
            started_at: "2026-07-17T10:00:00Z",
            completed_at: "2026-07-17T10:00:01Z",
            duration_ms: 1000,
            has_error: false,
            error_code: null,
            evaluation_status: "not_reviewed",
          },
        ],
        page: 1,
        page_size: 25,
        total: 1,
        total_pages: 1,
      },
    });
  });
  await page.route(`${apiBaseUrl}/ai/runs/${runId}`, async (route) => {
    await route.fulfill({
      json: {
        id: runId,
        created_at: "2026-07-17T10:00:00Z",
        updated_at: "2026-07-17T10:00:00Z",
        ticket_id: ticketId,
        conversation_id: "88888888-8888-4888-8888-888888888888",
        triggering_message_id: "99999999-9999-4999-8999-999999999999",
        status: "completed",
        workflow_name: "support_ticket_workflow",
        workflow_version: "1.0.0",
        intent: "refund_request",
        risk_level: "high",
        confidence: null,
        draft_response: null,
        requires_approval: false,
        state_json: {},
        started_at: "2026-07-17T10:00:00Z",
        completed_at: "2026-07-17T10:00:01Z",
        failed_at: null,
        error_message: null,
        steps: [],
        approval_requests: [],
      },
    });
  });
  await page.route(`${apiBaseUrl}/traces/agent-runs/${runId}`, async (route) => {
    await route.fulfill({
      json: {
        agent_run_id: runId,
        ticket_id: ticketId,
        status: "completed",
        intent: "refund_request",
        risk_level: "high",
        requires_approval: false,
        started_at: "2026-07-17T10:00:00Z",
        completed_at: "2026-07-17T10:00:01Z",
        total_duration_ms: 1000,
        steps: [],
        decisions: {},
        approval: null,
        assignment: null,
        lifecycle: null,
        notifications: [],
        memory_context: {},
        warnings: [],
      },
    });
  });
  await page.route(`${apiBaseUrl}/evaluations/agent-runs/**`, async (route) => {
    await route.fulfill({ json: [] });
  });

  await page.goto("/dashboard/agent-runs");
  await expect(page.getByText("T-10001")).toBeVisible();
  await page.locator(`a[href="/dashboard/agent-runs/${runId}"]`).click();

  await expect(page).toHaveURL(new RegExp(`/dashboard/agent-runs/${runId}$`));
  await expect(page.getByText("Invalid agent-run identifier")).toHaveCount(0);
  await expect(page.getByText("Agent run unavailable")).toHaveCount(0);
  await expect(page.getByText("Decision context")).toBeVisible();

  await page.goto("/dashboard/agent-runs");
  await expect(page.getByRole("link", { name: "T-10001" })).toHaveAttribute(
    "href",
    `/dashboard/tickets/${ticketId}`,
  );
});
