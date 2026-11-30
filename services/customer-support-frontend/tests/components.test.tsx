import { render, screen } from "@testing-library/react";
import { MetricCard } from "@/components/ui/metric-card";
import { ObjectTable } from "@/components/ui/object-table";
import { StatusBadge } from "@/components/ui/status-badge";

describe("shared operations components", () => {
  it("renders zero metric values", () => {
    render(<MetricCard label="Failed runs" value={0} />);
    expect(screen.getByText("0")).toBeInTheDocument();
  });

  it("humanizes unknown backend status values safely", () => {
    render(<StatusBadge value="legacy_manual_review" />);
    expect(screen.getByText("legacy manual review")).toBeInTheDocument();
  });

  it("uses meaningful table headings", () => {
    render(<ObjectTable rows={[{ queue_name: "Returns", active_assignments: 4 }]} />);
    expect(screen.getByRole("columnheader", { name: "Queue Name" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Active Assignments" })).toBeInTheDocument();
  });

  it("renders empty state message for TrendChart when data is empty", async () => {
    const { TrendChart } = await import("@/components/charts/analytics-charts");
    render(<TrendChart title="Ticket creation trend" data={[]} />);
    expect(screen.getByText("No trend data is available for this period.")).toBeInTheDocument();
    expect(screen.queryByTestId("responsive-container")).not.toBeInTheDocument();
  });
});
