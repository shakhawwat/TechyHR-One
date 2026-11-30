import { render, screen } from "@testing-library/react";
import { vi } from "vitest";
import { LifecycleStatus } from "@/components/workspace/lifecycle-controls";

describe("LifecycleStatus", () => {
  it("renders lifecycle rows without React key warnings", () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});

    render(
      <LifecycleStatus
        ticket={{
          id: "11111111-1111-4111-8111-111111111111",
          created_at: "2026-07-18T10:00:00Z",
          updated_at: "2026-07-18T10:05:00Z",
          customer_id: "22222222-2222-4222-8222-222222222222",
          assigned_to_id: null,
          ticket_number: "TKT-LIFE-001",
          subject: "Lifecycle warning check",
          summary: null,
          feedback_state: "not_requested",
          created_by_source: "manual",
          status: "resolved",
          priority: "high",
          category: "refund",
          resolved_at: "2026-07-18T10:10:00Z",
          closed_at: null,
          reopened_at: null,
          resolution_code: "refund_approved",
          resolution_summary: null,
          closure_reason: null,
          last_status_changed_at: "2026-07-18T10:10:00Z",
        }}
      />,
    );

    expect(screen.getAllByText("Resolved").length).toBeGreaterThan(0);
    expect(screen.getByText("refund_approved")).toBeInTheDocument();
    expect(
      consoleError.mock.calls.some(([firstArg]) =>
        String(firstArg).includes('Each child in a list should have a unique "key" prop.'),
      ),
    ).toBe(false);

    consoleError.mockRestore();
  });
});
