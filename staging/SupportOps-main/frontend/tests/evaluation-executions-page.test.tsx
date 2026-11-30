import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import ExecutionsPage from "@/app/dashboard/evaluations/executions/page";
import { server } from "./test-server";

const replace = vi.fn();
let params = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  useSearchParams: () => params,
}));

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
      <ExecutionsPage />
    </QueryClientProvider>,
  );
}

function mockExecutions(status = 200) {
  server.use(
    http.get("http://127.0.0.1:8000/evaluations/executions", ({ request }) => {
      if (status === 403) {
        return HttpResponse.json({ detail: "Forbidden" }, { status });
      }
      const url = new URL(request.url);
      return HttpResponse.json({
        items: [
          {
            id: "11111111-1111-4111-8111-111111111111",
            dataset_id: "22222222-2222-4222-8222-222222222222",
            dataset_name: "Regression Pack",
            dataset_version: "1.0.0",
            dataset_status: "active",
            triggered_by_user_id: "33333333-3333-4333-8333-333333333333",
            triggered_by_name: "Supervisor User",
            status: "completed",
            started_at: "2026-07-17T10:00:00Z",
            completed_at: "2026-07-17T10:00:01Z",
            created_at: "2026-07-17T10:00:00Z",
            duration_ms: 1000,
            total_cases: 4,
            passed_cases: 3,
            failed_cases: 1,
            error_cases: 0,
            pass_rate: 0.75,
            failure_rate: 0.25,
            error_rate: 0,
            average_latency_ms: 42,
            safety_violation_count: 0,
            has_errors: false,
            configuration_summary: { executor: "deterministic-mvp" },
          },
        ],
        page: Number(url.searchParams.get("page") ?? "1"),
        page_size: Number(url.searchParams.get("page_size") ?? "25"),
        total: 1,
        total_pages: 1,
      });
    }),
  );
}

describe("evaluation executions page", () => {
  beforeEach(() => {
    replace.mockReset();
    params = new URLSearchParams();
  });

  it("renders execution rows, metrics, row links, and UUID lookup", async () => {
    mockExecutions();

    renderPage();

    expect(await screen.findByText("Regression Pack")).toBeInTheDocument();
    expect(screen.getByText("75%")).toBeInTheDocument();
    expect(screen.getByText("42 ms")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "11111111" })).toHaveAttribute(
      "href",
      "/dashboard/evaluations/executions/11111111-1111-4111-8111-111111111111",
    );
    expect(screen.getByText("Open execution by UUID")).toBeInTheDocument();
  });

  it("updates URL-backed filters and pagination", async () => {
    mockExecutions();
    const user = userEvent.setup();

    renderPage();

    await screen.findByText("Regression Pack");
    await user.selectOptions(screen.getByLabelText("Status"), "completed");
    expect(replace).toHaveBeenLastCalledWith("/dashboard/evaluations/executions?status=completed&page=1");
    await user.selectOptions(screen.getByLabelText("Page size"), "50");
    expect(replace).toHaveBeenLastCalledWith("/dashboard/evaluations/executions?page_size=50&page=1");
  });

  it("renders forbidden state for 403 responses", async () => {
    mockExecutions(403);

    renderPage();

    expect(await screen.findByText("Forbidden", {}, { timeout: 3_000 })).toBeInTheDocument();
    expect(screen.queryByText("No executions match these filters")).not.toBeInTheDocument();
  });

  it("renders empty state for successful empty responses", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/evaluations/executions", () =>
        HttpResponse.json({
          items: [],
          page: 1,
          page_size: 25,
          total: 0,
          total_pages: 0,
        }),
      ),
    );

    renderPage();

    expect(await screen.findByText("No evaluation executions found")).toBeInTheDocument();
    expect(screen.getByText("Run an active dataset to generate execution evidence.")).toBeInTheDocument();
  });

  it("handles nullable and numeric-string fields safely", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/evaluations/executions", () =>
        HttpResponse.json({
          items: [
            {
              id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
              dataset_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
              dataset_name: null,
              dataset_version: "1.1.0",
              dataset_status: "failed",
              triggered_by_user_id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
              triggered_by_name: null,
              status: null,
              started_at: null,
              completed_at: null,
              created_at: "2026-07-17T10:00:00Z",
              duration_ms: "1250",
              total_cases: "4",
              passed_cases: "3",
              failed_cases: "1",
              error_cases: "0",
              pass_rate: "0.75",
              average_latency_ms: "42",
              has_errors: true,
              configuration_summary: {},
            },
          ],
          page: 1,
          page_size: 25,
          total: 1,
          total_pages: 1,
        }),
      ),
    );

    renderPage();

    expect(await screen.findByText("Unknown dataset")).toBeInTheDocument();
    expect(screen.getAllByText("Not recorded")).toHaveLength(2);
    expect(screen.getByText("42 ms")).toBeInTheDocument();
    expect(screen.getByText("75%")).toBeInTheDocument();
  });
});
