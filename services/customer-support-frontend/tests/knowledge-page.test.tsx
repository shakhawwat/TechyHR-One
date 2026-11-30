import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import KnowledgePage from "@/app/dashboard/memory/page";
import { server } from "./test-server";

let currentRole = "administrator";

vi.mock("@/providers/auth-provider", () => ({
  useAuth: () => ({ user: { role: currentRole }, role: currentRole }),
}));

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <KnowledgePage />
    </QueryClientProvider>,
  );
}

function document(overrides: Record<string, unknown> = {}) {
  return {
    id: "doc-1",
    title: "Refund policy",
    slug: "refund-policy",
    description: null,
    original_content: "Refunds are available within 30 days.",
    document_type: "refund",
    language: "en",
    mime_type: "text/plain",
    status: "active",
    tags: [],
    chunks: [{ id: "chunk-secret", content: "not displayed" }],
    document_metadata: {},
    content_hash: "hash",
    source_name: null,
    source_uri: null,
    processing_error: null,
    version: 1,
    activated_at: "2026-08-22T00:00:00Z",
    activated_by_id: null,
    archived_at: null,
    created_by_id: null,
    created_at: "2026-08-22T00:00:00Z",
    updated_at: "2026-08-22T00:00:00Z",
    ...overrides,
  };
}

describe("knowledge page", () => {
  beforeEach(() => {
    currentRole = "administrator";
  });

  it("renders readiness, document list, and hides embedding/vector internals", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/knowledge/readiness", () =>
        HttpResponse.json({ ready: true, reason: "Knowledge is ready.", active_documents: 1, usable_documents: 1, embedded_chunks: 2, usable_chunks: 2 }),
      ),
      http.get("http://127.0.0.1:8000/knowledge/documents", () => HttpResponse.json([document()])),
    );

    renderPage();

    expect(await screen.findByText("Knowledge readiness")).toBeInTheDocument();
    expect(screen.getByText("Knowledge is ready.")).toBeInTheDocument();
    expect(screen.getByText("Refund policy")).toBeInTheDocument();
    expect(screen.getByText("Usable content available")).toBeInTheDocument();
    expect(screen.queryByText("chunk-secret")).not.toBeInTheDocument();
    expect(screen.queryByText(/vector/i)).not.toBeInTheDocument();
  });

  it("shows a safe zero state when not ready and no documents exist", async () => {
    server.use(
      http.get("http://127.0.0.1:8000/knowledge/readiness", () =>
        HttpResponse.json({ ready: false, reason: "no_active_documents", active_documents: 0, usable_documents: 0, embedded_chunks: 0, usable_chunks: 0 }),
      ),
      http.get("http://127.0.0.1:8000/knowledge/documents", () => HttpResponse.json([])),
    );

    renderPage();

    expect(await screen.findByText("No knowledge documents yet")).toBeInTheDocument();
    expect(screen.getByText("No active knowledge documents")).toBeInTheDocument();
    expect(screen.queryByText("no_active_documents")).not.toBeInTheDocument();
  });

  it("creates, ingests, renames, and archives documents with supported APIs", async () => {
    const user = userEvent.setup();
    let created = false;
    let ingested = false;
    let renamed = false;
    let archived = false;
    server.use(
      http.get("http://127.0.0.1:8000/knowledge/readiness", () =>
        HttpResponse.json({ ready: false, reason: "Needs knowledge.", active_documents: 1, usable_documents: 0, embedded_chunks: 0, usable_chunks: 0 }),
      ),
      http.get("http://127.0.0.1:8000/knowledge/documents", () => HttpResponse.json([document({ status: "draft", chunks: [] })])),
      http.post("http://127.0.0.1:8000/knowledge/documents", async ({ request }) => {
        created = true;
        const body = await request.json() as Record<string, unknown>;
        expect(body.title).toBe("Shipping FAQ");
        return HttpResponse.json(document({ id: "created-doc", title: "Shipping FAQ", status: "draft" }), { status: 201 });
      }),
      http.post("http://127.0.0.1:8000/knowledge/documents/created-doc/ingest", () => {
        ingested = true;
        return HttpResponse.json({ chunks_created: 1, document: document({ id: "created-doc", title: "Shipping FAQ" }) });
      }),
      http.post("http://127.0.0.1:8000/knowledge/documents/doc-1/ingest", () => {
        ingested = true;
        return HttpResponse.json({ chunks_created: 1, document: document() });
      }),
      http.patch("http://127.0.0.1:8000/knowledge/documents/doc-1", () => {
        renamed = true;
        return HttpResponse.json(document({ title: "Updated policy" }));
      }),
      http.post("http://127.0.0.1:8000/knowledge/documents/doc-1/archive", () => {
        archived = true;
        return HttpResponse.json(document({ status: "archived" }));
      }),
    );

    renderPage();

    await user.type(await screen.findByLabelText("Title"), "Shipping FAQ");
    await user.type(screen.getByLabelText("Content"), "Customers can track shipping from their confirmation email.");
    await user.click(screen.getByRole("button", { name: "Create and ingest" }));
    await waitFor(() => expect(created).toBe(true));
    await waitFor(() => expect(ingested).toBe(true));

    await user.click(screen.getByRole("button", { name: "Rename" }));
    await user.clear(screen.getByLabelText("Document title"));
    await user.type(screen.getByLabelText("Document title"), "Updated policy");
    await user.click(screen.getByRole("button", { name: "Save title" }));
    await waitFor(() => expect(renamed).toBe(true));

    await user.click(screen.getByRole("button", { name: "Archive" }));
    await waitFor(() => expect(archived).toBe(true));
  });
});
