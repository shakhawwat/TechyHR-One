import { describe, expect, it } from "vitest";

import { safeInternalAppPath, safePostLoginPath } from "@/lib/auth/navigation";

describe("post-login navigation safety", () => {
  it("accepts normal internal dashboard paths", () => {
    expect(safeInternalAppPath("/dashboard")).toBe("/dashboard");
    expect(safeInternalAppPath("/dashboard/tickets/123?tab=notes")).toBe(
      "/dashboard/tickets/123?tab=notes",
    );
  });

  it("rejects protocol-relative and absolute external URLs", () => {
    expect(safeInternalAppPath("//evil.example")).toBeNull();
    expect(safeInternalAppPath("https://evil.example/dashboard")).toBeNull();
    expect(safeInternalAppPath("javascript:alert(1)")).toBeNull();
  });

  it("rejects malformed paths that normalize outside the application origin", () => {
    expect(safeInternalAppPath("\\evil.example")).toBeNull();
    expect(safeInternalAppPath("/\\evil.example")).toBeNull();
  });

  it("preserves support-agent route restrictions", () => {
    expect(safePostLoginPath("support_agent", "/dashboard/tickets/123?tab=notes")).toBe(
      "/dashboard/tickets/123?tab=notes",
    );
    expect(safePostLoginPath("support_agent", "/dashboard/approvals")).toBe(
      "/dashboard/tickets",
    );
  });

  it("preserves supervisor route restrictions", () => {
    expect(safePostLoginPath("supervisor", "/dashboard/approvals")).toBe(
      "/dashboard/approvals",
    );
    expect(safePostLoginPath("supervisor", "/dashboard/evaluations")).toBe(
      "/dashboard",
    );
  });

  it("allows administrators to navigate only to safe internal dashboard paths", () => {
    expect(safePostLoginPath("administrator", "/dashboard/workforce?view=capacity")).toBe(
      "/dashboard/workforce?view=capacity",
    );
    expect(safePostLoginPath("administrator", "//evil.example")).toBe("/dashboard");
    expect(safePostLoginPath("administrator", "https://evil.example")).toBe("/dashboard");
  });
});
