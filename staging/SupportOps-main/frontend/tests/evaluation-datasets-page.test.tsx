import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import DatasetsPage from "@/app/dashboard/evaluations/datasets/page";
import { server } from "./test-server";

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({
    user: {
      id: "admin-user",
      full_name: "Admin User",
      role: "administrator",
    },
    status: "authenticated",
    token: "staff-token",
  }),
}));

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <DatasetsPage />
    </QueryClientProvider>,
  );
}

describe("evaluation datasets page", () => {
  it("renders populated array response and dataset UUID link", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/evaluations/datasets", () =>
        HttpResponse.json([
          {
            id: "11111111-1111-4111-8111-111111111111",
            name: "Regression Pack",
            description: "List endpoint fixture",
            version: "1.0.0",
            status: "active",
            created_by_user_id: "22222222-2222-4222-8222-222222222222",
            case_count: 3,
            metadata_json: {},
            created_at: "2026-07-17T10:00:00Z",
          },
        ]),
      ),
    );

    renderPage();

    expect(await screen.findByText("Regression Pack")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Regression Pack" })).toHaveAttribute(
      "href",
      "/dashboard/evaluations/datasets/11111111-1111-4111-8111-111111111111",
    );
  });

  it("renders empty state for successful empty responses", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/evaluations/datasets", () =>
        HttpResponse.json([]),
      ),
    );

    renderPage();

    expect(await screen.findByText("No evaluation datasets found")).toBeInTheDocument();
    expect(screen.getByText("Create a dataset to begin regression testing.")).toBeInTheDocument();
  });

  it("handles paginated items shape and null optional fields safely", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/evaluations/datasets", () =>
        HttpResponse.json({
          items: [
            {
              id: "33333333-3333-4333-8333-333333333333",
              name: "Fallback Dataset",
              description: null,
              version: "2.0.0",
              status: "draft",
              created_by_user_id: "44444444-4444-4444-8444-444444444444",
              case_count: 0,
              metadata_json: {},
              created_at: "2026-07-17T12:00:00Z",
            },
          ],
        }),
      ),
    );

    renderPage();

    expect(await screen.findByText("Fallback Dataset")).toBeInTheDocument();
    expect(screen.getByText("No description provided.")).toBeInTheDocument();
  });

  it("shows API error state", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/evaluations/datasets", () =>
        HttpResponse.json({ detail: "Forbidden" }, { status: 403 }),
      ),
    );

    renderPage();

    expect(await screen.findByText("Unable to load data")).toBeInTheDocument();
  });
});
