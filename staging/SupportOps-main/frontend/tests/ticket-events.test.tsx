import { render, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import { afterEach, describe, expect, test, vi } from "vitest";
import { customerTokenStore, tokenStore } from "@/lib/api/auth";
import { useTicketEvents } from "@/hooks/use-ticket-events";

const ticketId = "11111111-1111-4111-8111-111111111111";

function sseResponse(chunks: string[], signal?: AbortSignal) {
  return new Response(
    new ReadableStream({
      start(controller) {
        for (const chunk of chunks) {
          controller.enqueue(new TextEncoder().encode(chunk));
        }
        controller.close();
      },
      cancel() {
        signal?.throwIfAborted();
      },
    }),
    {
      status: 200,
      headers: { "Content-Type": "text/event-stream" },
    },
  );
}

function openStream(signal?: AbortSignal) {
  return new Response(
    new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(": connected\n\n"));
      },
      cancel() {
        signal?.throwIfAborted();
      },
    }),
    {
      status: 200,
      headers: { "Content-Type": "text/event-stream" },
    },
  );
}

function eventChunk() {
  return [
    ": connected\n\n",
    "id: evt-1\n",
    "event: message.committed\n",
    "data: {",
    `"event_id":"evt-1",`,
    `"event_type":"message.committed",`,
    `"ticket_id":"${ticketId}",`,
    `"conversation_id":"22222222-2222-4222-8222-222222222222",`,
    `"message_id":"33333333-3333-4333-8333-333333333333",`,
    `"occurred_at":"2026-07-23T00:00:00Z"`,
    "}\n\n",
  ].join("");
}

function CustomerSubscriber() {
  const queryClient = useQueryClient();
  useTicketEvents({
    ticketId,
    scope: "customer",
    onOpen: () => {
      void queryClient.invalidateQueries({ queryKey: ["customer", "ticket", ticketId, "detail"] });
    },
    onMessageCommitted: () => {
      void queryClient.invalidateQueries({ queryKey: ["customer", "ticket", ticketId, "messages"] });
      void queryClient.invalidateQueries({ queryKey: ["customer", "tickets"] });
    },
  });
  return null;
}

function StaffSubscriber() {
  const queryClient = useQueryClient();
  useTicketEvents({
    ticketId,
    scope: "staff",
    onOpen: () => {
      void queryClient.invalidateQueries({ queryKey: ["workspace", ticketId] });
    },
    onMessageCommitted: () => {
      void queryClient.invalidateQueries({ queryKey: ["workspace", ticketId] });
      void queryClient.invalidateQueries({ queryKey: ["tickets"] });
    },
  });
  return null;
}

function renderWithClient(component: React.ReactNode, client = new QueryClient()) {
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        {component}
      </QueryClientProvider>,
    ),
  };
}

function headerValue(headers: HeadersInit | undefined, key: string) {
  if (headers instanceof Headers) return headers.get(key);
  if (Array.isArray(headers)) {
    return headers.find(([name]) => name.toLowerCase() === key.toLowerCase())?.[1];
  }
  return headers?.[key];
}

function sseCalls(fetchMock: ReturnType<typeof vi.spyOn>) {
  return fetchMock.mock.calls.filter(
    (call: Parameters<typeof fetch>) =>
      headerValue(call[1]?.headers, "Accept") === "text/event-stream",
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("useTicketEvents", () => {
  test("SSE event invalidates customer detail, messages, and list queries", async () => {
    customerTokenStore.set("customer-token");
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(sseResponse([eventChunk()]));
    const { client } = renderWithClient(<CustomerSubscriber />);
    const invalidate = vi.spyOn(client, "invalidateQueries");

    await waitFor(() => {
      expect(invalidate).toHaveBeenCalledWith({
        queryKey: ["customer", "ticket", ticketId, "detail"],
      });
      expect(invalidate).toHaveBeenCalledWith({
        queryKey: ["customer", "ticket", ticketId, "messages"],
      });
      expect(invalidate).toHaveBeenCalledWith({
        queryKey: ["customer", "tickets"],
      });
    });
    const sseCall = sseCalls(fetchMock)[0];
    expect(headerValue(sseCall?.[1]?.headers, "Authorization")).toBe(
      "Bearer customer-token",
    );
  });

  test("SSE event invalidates agent workspace and ticket list queries", async () => {
    tokenStore.set("staff-token");
    vi.spyOn(globalThis, "fetch").mockResolvedValue(sseResponse([eventChunk()]));
    const { client } = renderWithClient(<StaffSubscriber />);
    const invalidate = vi.spyOn(client, "invalidateQueries");

    await waitFor(() => {
      expect(invalidate).toHaveBeenCalledWith({
        queryKey: ["workspace", ticketId],
      });
      expect(invalidate).toHaveBeenCalledWith({
        queryKey: ["tickets"],
      });
    });
  });

  test("component unmount closes the active stream", async () => {
    tokenStore.set("staff-token");
    let capturedSignal: AbortSignal | undefined;
    vi.spyOn(globalThis, "fetch").mockImplementation((_, init) => {
      if (headerValue(init?.headers, "Accept") === "text/event-stream") {
        capturedSignal = init?.signal as AbortSignal;
      }
      return Promise.resolve(openStream(capturedSignal));
    });

    const rendered = renderWithClient(<StaffSubscriber />);
    await waitFor(() => expect(capturedSignal).toBeDefined());
    rendered.unmount();

    expect(capturedSignal?.aborted).toBe(true);
  });

  test("duplicate rerender does not create a duplicate connection", async () => {
    tokenStore.set("staff-token");
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation((_, init) =>
        Promise.resolve(openStream(init?.signal as AbortSignal)),
      );

    const rendered = renderWithClient(<StaffSubscriber />);
    await waitFor(() => expect(sseCalls(fetchMock)).toHaveLength(1));
    rendered.rerender(
      <QueryClientProvider client={rendered.client}>
        <StaffSubscriber />
      </QueryClientProvider>,
    );

    expect(sseCalls(fetchMock)).toHaveLength(1);
  });

  test("missing token preserves polling fallback by skipping SSE connection", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");

    renderWithClient(<CustomerSubscriber />);

    await new Promise((resolve) => window.setTimeout(resolve, 0));
    expect(fetchMock).not.toHaveBeenCalled();
  });

  test("terminal staff 403 stops the stream instead of reconnecting", async () => {
    tokenStore.set("staff-token");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((_, init) => {
      if (headerValue(init?.headers, "Accept") === "text/event-stream") {
        return Promise.resolve(new Response(null, { status: 403 }));
      }
      return Promise.resolve(
        new Response(JSON.stringify({ ok: true }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    });

    renderWithClient(<StaffSubscriber />);

    await waitFor(() => expect(sseCalls(fetchMock)).toHaveLength(1));
    await new Promise((resolve) => window.setTimeout(resolve, 100));

    expect(sseCalls(fetchMock)).toHaveLength(1);
  });
});
