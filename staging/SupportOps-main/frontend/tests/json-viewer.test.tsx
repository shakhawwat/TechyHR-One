import { render, screen } from "@testing-library/react";
import { JsonViewer, maskSecrets } from "@/components/ui/json-viewer";

describe("secret masking", () => {
  it("masks sensitive keys recursively while preserving safe values", () => {
    expect(maskSecrets({ authorization: "Bearer abc", nested: { card_number: "4111", result: "safe" } })).toEqual({
      authorization: "[MASKED]",
      nested: { card_number: "[MASKED]", result: "safe" },
    });
  });

  it("renders null safely and labels copy as safe", () => {
    render(<JsonViewer value={null} label="Trace output" />);
    expect(screen.getByText("null")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy safe Trace output" })).toBeInTheDocument();
  });
});
