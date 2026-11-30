import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import OverviewPage from "@/app/dashboard/page";
import { server } from "./test-server";

const replace = vi.fn();
let currentRole: "support_agent" | "supervisor" | "administrator" =
  "support_agent";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({
    user: {
      id: `user-${currentRole}`,
      full_name: "Role Isolation User",
      role: currentRole,
    },
    status: "authenticated",
    token: "staff-token",
  }),
}));

function renderWithClient(component: React.ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      {component}
    </QueryClientProvider>,
  );
}

describe("role-specific dashboard isolation", () => {
  beforeEach(() => {
    replace.mockReset();
    currentRole = "support_agent";
  });

  it("redirects support agents away from overview without analytics calls", async () => {
    let analyticsCalls = 0;
    server.use(
      http.get("http://127.0.0.1:8000/analytics/:metric", () => {
        analyticsCalls += 1;
        return HttpResponse.json({}, { status: 403 });
      }),
    );

    renderWithClient(<OverviewPage />);

    expect(screen.getByText("Opening your workspace")).toBeInTheDocument();
    await waitFor(() =>
      expect(replace).toHaveBeenCalledWith("/dashboard/tickets"),
    );
    expect(analyticsCalls).toBe(0);
  });
});
