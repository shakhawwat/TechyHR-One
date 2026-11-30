import { render, screen } from "@testing-library/react";
import type React from "react";
import { vi } from "vitest";
import { AppProviders } from "@/providers/app-providers";

const themeProvider = vi.hoisted(
  () =>
    vi.fn(({ children }: { children: React.ReactNode }) => (
      <>{children}</>
    )),
);

vi.mock("next-themes", () => ({
  ThemeProvider: (props: {
    children: React.ReactNode;
    [key: string]: unknown;
  }) => themeProvider(props),
}));

describe("app theme provider", () => {
  beforeEach(() => {
    themeProvider.mockClear();
  });

  it("defaults SupGent to persisted light theme with optional dark mode", () => {
    render(
      <AppProviders>
        <div>SupGent app</div>
      </AppProviders>,
    );

    expect(screen.getByText("SupGent app")).toBeInTheDocument();
    expect(themeProvider).toHaveBeenCalledWith(
      expect.objectContaining({
        attribute: "class",
        defaultTheme: "light",
        enableSystem: false,
        storageKey: "supgent-theme",
      }),
    );
  });
});
