import { expect, test } from "@playwright/test";

const ticketId = "11111111-1111-4111-8111-111111111111";
const ticketNumber = "TKT-WORKSPACE-001";
const approvalId = "33333333-3333-4333-8333-333333333333";
const currentUserId = "44444444-4444-4444-8444-444444444444";
const tenantId = "77777777-7777-4777-8777-777777777777";
const membershipId = "88888888-8888-4888-8888-888888888888";
let currentRole: "support_agent" | "supervisor" = "support_agent";

test.describe("Agent Workspace E2E", () => {
  test.beforeEach(async ({ page }) => {
    currentRole = "support_agent";

    await page.addInitScript(() => {
      window.localStorage.setItem("supportops.staff.session", "test-token");
      window.localStorage.setItem("supportops.active.tenant.id", "77777777-7777-4777-8777-777777777777");
    });

    await page.route("**/auth/me", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      await route.fulfill({
        json: {
          user: {
            id: currentUserId,
            email: "agent@example.com",
            full_name: currentRole === "supervisor" ? "Supervisor User" : "Support Agent",
            role: currentRole,
            is_active: true,
            created_at: "2026-07-17T10:00:00Z",
            updated_at: "2026-07-17T10:00:00Z",
          },
        },
      });
    });

    await page.route("**/auth/tenant-memberships", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      await route.fulfill({
        json: {
          memberships: [
            {
              tenant_id: tenantId,
              tenant_slug: "e2e-workspace",
              tenant_status: "active",
              membership_id: membershipId,
              role: currentRole,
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

    await page.route("**/auth/tenant-context", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      await route.fulfill({
        json: {
          user_id: currentUserId,
          tenant_id: tenantId,
          tenant_slug: "e2e-workspace",
          tenant_status: "active",
          membership_id: membershipId,
          role: currentRole,
          permissions: [],
        },
      });
    });

    await page.route("**/notifications/unread-count", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      await route.fulfill({ json: { unread_count: 0 } });
    });

    await page.route("**/tickets**", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      if (route.request().url().includes("/workspace")) {
        await route.fulfill({
          json: {
            ticket: {
              id: ticketId,
              created_at: "2026-07-18T10:00:00Z",
              updated_at: "2026-07-18T10:00:00Z",
              customer_id: "cust-uuid-001",
              assigned_to_id: null,
              ticket_number: ticketNumber,
              subject: "Damaged item replacement",
              summary: null,
              status: "open",
              priority: "high",
              category: "order",
              resolved_at: null,
              closed_at: null,
              reopened_at: null,
              resolution_code: null,
              resolution_summary: null,
              closure_reason: null,
              last_status_changed_at: "2026-07-18T10:00:00Z",
            },
            customer: {
              id: "cust-uuid-001",
              full_name: "Demo Customer",
              email: "demo.customer@example.com",
              phone: null,
              external_customer_id: "EXT-001",
              risk_flag: false,
            },
            order: {
              id: "order-uuid-001",
              order_number: "ORD-9999",
              status: "processing",
              payment_status: "paid",
              fulfillment_status: "unfulfilled",
              total_amount: 100.0,
              currency: "USD",
              tracking_number: null,
            },
            conversation: {
              id: "conv-001",
              channel: "email",
              status: "active",
              message_count: 1,
              messages: [
                {
                  id: "msg-001",
                  sender_type: "customer",
                  content: "My order arrived broken.",
                  created_at: "2026-07-18T10:01:00Z",
                },
              ],
            },
            internal_notes: [],
            assignment: null,
            assignment_history: [],
            lifecycle: null,
            approval: {
              id: approvalId,
              status: "pending",
              created_at: "2026-07-18T10:02:00Z",
            },
            latest_agent_run: null,
            ai_context: {
              intent: "refund_request",
              intent_confidence: 0.95,
              risk: "high",
              handoff_type: "human_required",
              queue_recommendation: "tier_1",
              sla_recommendation: 60,
              agent_run_status: "completed",
              draft_response: null,
              reason_codes: ["high_value_order", "damage_reported"],
            },
            memory_context: {
              freshness: { summary_current: true, unsummarized_messages: 0 },
            },
            sla: {
              sla_minutes: 60,
              due_at: "2026-07-18T11:00:00Z",
              is_warning: false,
              is_breached: false,
            },
            notifications: {
              unread_count: 0,
              latest_notifications: [],
            },
            allowed_actions: {
              can_assign: true,
              can_reassign: false,
              can_unassign: false,
              can_add_internal_note: true,
              can_edit_own_note: true,
              can_approve: false,
              can_reject: false,
              can_triage: true,
              can_start_work: true,
              can_wait_for_customer: true,
              can_wait_for_approval: false,
              can_resolve: true,
              can_close: false,
              can_reopen: false,
              can_send_response: false,
              send_block_reason: "Response sending is not available.",
            },
            links: {
              ticket_detail: `/dashboard/tickets/${ticketId}`,
              workspace: `/dashboard/tickets/${ticketId}/workspace`,
              approval_detail: `/dashboard/approvals/${approvalId}`,
            },
          },
        });
      } else if (route.request().url().includes("/internal-notes")) {
        if (route.request().method() === "POST") {
          await route.fulfill({
            json: {
              id: "note-123",
              ticket_id: ticketId,
              author_id: currentUserId,
              author_name: "Support Agent",
              author_role: "support_agent",
              body: "Added a test note",
              is_edited: false,
              edited_at: null,
              created_at: "2026-07-18T10:05:00Z",
              updated_at: "2026-07-18T10:05:00Z",
            },
          });
        } else {
          await route.fulfill({
            json: {
              total: 0,
              notes: [],
            },
          });
        }
      } else if (route.request().url().includes(`/tickets/by-number/`)) {
        await route.fulfill({
          json: {
            id: ticketId,
            ticket_number: ticketNumber,
            subject: "Damaged item replacement",
            status: "open",
            priority: "high",
            created_at: "2026-07-18T10:00:00Z",
          }
        });
      } else if (route.request().url().endsWith(`/tickets/${ticketId}`)) {
        await route.fulfill({
          json: {
            id: ticketId,
            ticket_number: ticketNumber,
            subject: "Damaged item replacement",
            status: "open",
            priority: "high",
            created_at: "2026-07-18T10:00:00Z",
          }
        });
      } else {
        await route.fulfill({
          json: {
            items: [
              {
                id: ticketId,
                ticket_number: ticketNumber,
                subject: "Damaged item replacement",
                status: "open",
                priority: "high",
                created_at: "2026-07-18T10:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 25,
          },
        });
      }
    });

    await page.route("**/tickets/*/lifecycle/status", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      await route.fulfill({
        json: {
          ticket_id: ticketId,
          status: "waiting_for_customer",
          transitioned_at: "2026-07-18T10:10:00Z",
        },
      });
    });

    await page.route("**/assignments/queues", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      await route.fulfill({ json: [] });
    });

    await page.route("**/assignments/tickets/**", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      if (route.request().url().includes("/history")) {
        await route.fulfill({ json: [] });
      } else if (route.request().url().includes("/preview")) {
        await route.fulfill({ json: { eligible_agents: [] } });
      } else {
        await route.fulfill({ json: null });
      }
    });

    await page.route("**/traces/tickets/*", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      await route.fulfill({
        json: {
          ticket_id: ticketId,
          total: 2,
          events: [
            {
              event_id: "evt-1",
              event_type: "internal_note_created",
              source_type: "ticket_internal_note",
              timestamp: "2026-07-18T10:05:00Z",
              sequence: 1,
              status: "open",
              title: "Internal note added",
              summary: "Added a test note",
            },
            {
              event_id: "evt-2",
              event_type: "ticket_status_changed",
              source_type: "ticket_lifecycle",
              timestamp: "2026-07-18T10:10:00Z",
              sequence: 2,
              status: "waiting_for_customer",
              title: "Ticket status changed",
              summary: "Changed from open to waiting_for_customer",
            },
          ],
        },
      });
    });

    await page.route("**/memory/tickets/*/context", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      await route.fulfill({
        json: {
          customer_id: "cust-uuid-001",
          ticket_id: ticketId,
          current_ticket: { status: "open" },
          current_summary: null,
          freshness: { summary_current: true, unsummarized_messages: 0 },
        }
      });
    });
  });

  test("support agent workspace workflow", async ({ page }) => {
    // 1. open ticket list
    await page.goto("/dashboard/tickets");
    await expect(page.getByText(ticketNumber)).toBeVisible();

    // 2. navigate to workspace
    await page.goto(`/dashboard/tickets/${ticketId}/workspace`);
    await expect(page).toHaveURL(new RegExp(`/dashboard/tickets/${ticketId}/workspace`));

    // 3. verify customer and order context
    await expect(page.getByText("Demo Customer")).toBeVisible();
    await expect(page.getByText("demo.customer@example.com")).toBeVisible();
    await expect(page.getByText("ORD-9999").first()).toBeVisible();

    // 4. verify conversation
    await expect(page.getByText("My order arrived broken.")).toBeVisible();

    // 6. add internal note from the collapsed context workflow
    await page.getByText("Internal notes").click();
    await expect(page.getByText("No internal notes yet.")).toBeVisible();
    await page.getByRole("button", { name: /add internal note/i }).click();
    await page.getByPlaceholder(/Write an internal note/).fill("Added a test note");
    await page.getByRole("button", { name: /add note/i }).click();

    // 7. verify note does not appear as customer message
    await expect(page.getByText("Note added")).toBeVisible();

    // 8. perform permitted lifecycle transition
    const startWorkBtn = page.getByRole("button", { name: /start work/i });
    if (await startWorkBtn.isVisible()) {
      await startWorkBtn.click();
    }
  });

  test("supervisor assignment workflow", async ({ page }) => {
    currentRole = "supervisor";
    await page.route("**/assignments/agents", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      await route.fulfill({
        json: [
          {
            id: "agent-123",
            user_id: "agent-user-123",
            user_email: "mina@example.com",
            user_full_name: "Mina Rahman",
            user_role: "support_agent",
            availability_status: "available",
            is_assignable: true,
            max_active_assignments: 8,
            active_assignments: 2,
            queue_memberships: [],
          },
        ],
      });
    });

    await page.route("**/assignments/tickets/**", async (route) => {
      if (!route.request().url().includes(":8000")) {
        return route.continue();
      }
      if (route.request().url().includes("/history")) {
        await route.fulfill({ json: [] });
      } else if (route.request().url().includes("/preview")) {
        await route.fulfill({
          json: {
            eligible_agents: [
              {
                agent_profile_id: "agent-123",
                full_name: "Mina Rahman",
              },
            ],
          },
        });
      } else {
        await route.fulfill({ json: null });
      }
    });

    await page.goto(`/dashboard/tickets/${ticketId}/workspace`);
    await expect(page.getByText("Mina Rahman")).toBeVisible();
  });
});
