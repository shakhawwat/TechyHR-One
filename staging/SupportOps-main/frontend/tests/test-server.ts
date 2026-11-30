import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

export const server = setupServer(
  http.get("http://127.0.0.1:8000/assignments/agents", () =>
    HttpResponse.json([]),
  ),
  http.post(
    "http://127.0.0.1:8000/assignments/tickets/:ticketId/preview",
    () => HttpResponse.json({ eligible_agents: [] }),
  ),
  http.get("http://127.0.0.1:8000/onboarding", () =>
    HttpResponse.json({
      tenant: {
        id: "tenant-default",
        name: "Default Workspace",
        slug: "default-workspace",
        status: "active",
        created_at: "2026-08-22T00:00:00Z",
        updated_at: "2026-08-22T00:00:00Z",
      },
      membership: {
        tenant_id: "tenant-default",
        tenant_slug: "default-workspace",
        tenant_status: "active",
        membership_id: "membership-default",
        role: "administrator",
        permissions: ["tickets:read"],
      },
      steps: [],
      completed_steps: 0,
      total_steps: 0,
      can_launch: true,
      complete: true,
      current_step: "launch",
      readiness_score: 100,
      status: "completed",
      blocking_reasons: [],
      generated_at: "2026-08-22T00:00:00Z",
      subscription: null,
    }),
  ),
);
