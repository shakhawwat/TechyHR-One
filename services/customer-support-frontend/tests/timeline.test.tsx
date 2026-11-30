import { fireEvent, render, screen } from "@testing-library/react";
import { Timeline } from "@/components/trace/timeline";
import type { TraceEvent } from "@/types/domain";

const base = {
  source_id: "source",
  status: "completed",
  summary: "Safe summary",
  reason_codes: [],
  input_references: [],
  output_json: {},
  metadata_json: {},
} satisfies Partial<TraceEvent>;

const events = [
  { ...base, event_id: "later", event_type: "step_completed", source_type: "agent_step", timestamp: "2026-01-02T10:00:00Z", sequence: 2, title: "Second step" },
  { ...base, event_id: "earlier", event_type: "message_created", source_type: "message", timestamp: "2026-01-02T09:00:00Z", sequence: 1, title: "First event" },
] as TraceEvent[];

describe("Timeline", () => {
  it("orders events chronologically", () => {
    render(<Timeline events={events} />);
    const headings = screen.getAllByRole("heading", { level: 3 });
    expect(headings.map((heading) => heading.textContent)).toEqual(["First event", "Second step"]);
  });

  it("filters by event category", () => {
    render(<Timeline events={events} />);
    fireEvent.click(screen.getByRole("button", { name: "Message" }));
    expect(screen.getByText("First event")).toBeInTheDocument();
    expect(screen.queryByText("Second step")).not.toBeInTheDocument();
  });

  it("renders missing timing without crashing", () => {
    render(<Timeline events={[{ ...events[0], duration_ms: undefined }]} />);
    expect(screen.getByText("Second step")).toBeInTheDocument();
  });
});
