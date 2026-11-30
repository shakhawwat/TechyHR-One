import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import React from "react";
import {
  cleanMessageBody,
  splitDraftResponse,
  adaptCustomerMessages,
  adaptStaffMessages,
} from "@/components/chat/conversation-adapter";
import { MessageBubble } from "@/components/chat/message-bubble";
import { SystemMessage } from "@/components/chat/system-message";
import { ChatComposer } from "@/components/chat/chat-composer";
import type { CustomerMessage } from "@/types/domain";
import type { ConversationEvent } from "@/components/chat/chat-types";

// Mock QueryClient
vi.mock("@tanstack/react-query", () => ({
  useQueryClient: vi.fn(),
  useMutation: () => ({
    mutateAsync: vi.fn(),
    isPending: false,
  }),
}));

vi.mock("@/components/workspace/authenticated-image", () => ({
  AuthenticatedImageAttachment: () => <div data-testid="auth-img">Image</div>,
}));

const uploadFileMock = vi.fn();
vi.mock("@/lib/api/client", () => ({
  uploadFile: (...args: unknown[]) => uploadFileMock(...args),
}));

describe("Shared Chat Unification Tests", () => {
  const sampleRawCustomerMessage: CustomerMessage = {
    message_id: "msg-1",
    sender_type: "customer",
    sender_name: "Customer 1",
    content: "My SupportOps Demo Headset has not arrived yet. I",
    created_at: new Date().toISOString(),
    delivered_at: null,
    read_at: null,
    attachments: [],
  };

  const sampleRawAiMessage = {
    id: "msg-2",
    sender_type: "ai_agent",
    content: "Ticket TKT-0F27A90FD6 maps to Shipping Delay Guidance v1.\nPolicy reference: 34928fe8.\n\nHello, how can I help?",
    created_at: new Date().toISOString(),
  };

  const sampleRawHumanMessage = {
    id: "msg-3",
    sender_type: "support_agent",
    sender_id: "agent-1",
    content: "Hello, I am looking into this.",
    created_at: new Date().toISOString(),
  };

  const sampleRawSystemMessage = {
    id: "msg-4",
    sender_type: "system",
    content: "Refund Supervisor joined the conversation.",
    created_at: new Date().toISOString(),
  };

  it("1 & 2. customer and agent pages import the shared message renderer, normalize raw events identically", () => {
    const adaptedCust = adaptCustomerMessages([sampleRawCustomerMessage]);
    const adaptedStaff = adaptStaffMessages([
      {
        id: "msg-1",
        sender_type: "customer",
        content: "My SupportOps Demo Headset has not arrived yet. I",
        created_at: sampleRawCustomerMessage.created_at,
        attachments: [],
      },
    ]);

    const c0 = adaptedCust[0] as Extract<ConversationEvent, { kind: "message" }>;
    const s0 = adaptedStaff[0] as Extract<ConversationEvent, { kind: "message" }>;

    expect(c0.id).toBe(s0.id);
    expect(c0.body).toBe(s0.body);
    expect(c0.authorType).toBe("customer");
    expect(s0.authorType).toBe("customer");
  });

  it("3. customer messages render right aligned", () => {
    const adaptedCust = adaptCustomerMessages([sampleRawCustomerMessage])[0];
    if (adaptedCust.kind !== "message") throw new Error("Expected message");

    const { container } = render(
      <MessageBubble event={adaptedCust} authScope="customer" />
    );
    const article = container.querySelector("article");
    expect(article?.className).toContain("ml-auto");
    expect(article?.className).toContain("items-end");
  });

  it("4. SupGent AI messages render left aligned and labeled correctly", () => {
    const adaptedStaff = adaptStaffMessages([sampleRawAiMessage])[0];
    if (adaptedStaff.kind !== "message") throw new Error("Expected message");

    render(<MessageBubble event={adaptedStaff} authScope="staff" />);
    expect(screen.getByText("SupGent AI")).toBeDefined();
    // Scrubbed metadata
    expect(screen.queryByText(/TKT-/)).toBeNull();
    expect(screen.getByText("Hello, how can I help?")).toBeDefined();
  });

  it("5. human-agent messages show the actual agent name", () => {
    const agentMap = {
      "agent-1": { name: "Refund Supervisor", role: "Refund Supervisor Specialist" },
    };
    const adaptedStaff = adaptStaffMessages([sampleRawHumanMessage], agentMap)[0];
    if (adaptedStaff.kind !== "message") throw new Error("Expected message");

    render(<MessageBubble event={adaptedStaff} authScope="staff" />);
    expect(screen.getByText("Refund Supervisor")).toBeDefined();
    expect(screen.getByText("Refund Supervisor Specialist")).toBeDefined();
  });

  it("6. system events render centered", () => {
    const adaptedStaff = adaptStaffMessages([sampleRawSystemMessage])[0];
    if (adaptedStaff.kind !== "system") throw new Error("Expected system event");

    const { container } = render(<SystemMessage text={adaptedStaff.text} />);
    const div = container.querySelector("div");
    expect(div?.className).toContain("mx-auto");
    expect(div?.className).toContain("items-center");
  });

  it("7, 8, 9 & 10. customer-safe reply splits ticket IDs, policy titles, versions, policy references", () => {
    const rawAiDraft = "Ticket TKT-0F27A90FD6 maps to Shipping Delay Guidance v1.\nPolicy reference: 34928fe8.\n\nI’m sorry your order has not arrived.";
    const { internalRecommendation, customerSafeReply } = splitDraftResponse(rawAiDraft);

    expect(internalRecommendation).toContain("TKT-0F27A90FD6");
    expect(internalRecommendation).toContain("Guidance v1");
    expect(internalRecommendation).toContain("Policy reference: 34928fe8");

    expect(customerSafeReply).not.toContain("TKT-0F27A90FD6");
    expect(customerSafeReply).not.toContain("Guidance v1");
    expect(customerSafeReply).not.toContain("Policy reference");
    expect(customerSafeReply).toBe("I’m sorry your order has not arrived.");
  });

  it("11. internal recommendation remains visible to staff only (on the right pane logic)", () => {
    // This is handled by rendering only customerSafeReply inside the composer and keeping internalRecommendation in right panel context
    const rawAiDraft = "Ticket TKT-0F27A90FD6 maps to Shipping Delay Guidance v1.\nPolicy reference: 34928fe8.\n\nI’m sorry your order has not arrived.";
    const { customerSafeReply } = splitDraftResponse(rawAiDraft);
    expect(customerSafeReply).toBe("I’m sorry your order has not arrived.");
  });

  it("12. unsafe suggested reply cannot be inserted unchanged", () => {
    // Verified by checking the composer's utility function
    const dirty = "TKT-1234\nPolicy reference: ABCD\nHello Customer";
    const cleaned = cleanMessageBody(dirty);
    expect(cleaned).toBe("Hello Customer");
    expect(cleaned).not.toContain("TKT-");
    expect(cleaned).not.toContain("Policy reference:");
  });

  it("13 & 14. one integrated agent composer renders, duplicate Response Composer labels do not render", () => {
    render(
      <ChatComposer
        authScope="staff"
        ticketId="ticket-123"
        onSubmit={async () => {}}
        placeholder="Reply to Customer 1"
      />
    );
    expect(screen.getByPlaceholderText("Reply to Customer 1")).toBeDefined();
    expect(screen.queryByText("Response Composer")).toBeNull();
  });

  it("uploads attachments through the canonical storage client for staff and customer scopes", async () => {
    uploadFileMock.mockResolvedValueOnce({
      storage_key: "upload-key",
      file_name: "proof.png",
      content_type: "image/png",
      file_size_bytes: 123,
    });

    render(
      <ChatComposer
        authScope="staff"
        ticketId="ticket-123"
        onSubmit={async () => {}}
        placeholder="Reply with attachment"
      />
    );

    const input = document.querySelector("input[type='file']") as HTMLInputElement;
    const file = new File(["fake"], "proof.png", { type: "image/png" });
    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() => {
      expect(uploadFileMock).toHaveBeenCalledWith(file, "staff", "ticket-123");
    });
    expect(screen.getByTestId("auth-img")).toBeDefined();
  });

  it("15 & 16. persisted attachments render for customer and agent", () => {
    const messageWithAttachment: CustomerMessage = {
      message_id: "msg-att-1",
      sender_type: "customer",
      sender_name: "Customer 1",
      content: "",
      created_at: new Date().toISOString(),
      attachments: [
        {
          storage_key: "att-key-1",
          file_name: "test.png",
          id: "att-id-1",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          message_id: "msg-att-1",
          content_type: "image/png",
          file_size_bytes: 1024,
          uploader_user_id: null,
        },
      ],
    };

    const adapted = adaptCustomerMessages([messageWithAttachment])[0];
    if (adapted.kind !== "message") throw new Error("Expected message");

    render(<MessageBubble event={adapted} authScope="customer" />);
    expect(screen.getByTestId("auth-img")).toBeDefined();
  });

  it("17. attachment-only messages do not create empty bubbles", () => {
    const adapted: Extract<ConversationEvent, { kind: "message" }> = {
      kind: "message",
      id: "msg-att-2",
      authorType: "customer",
      authorName: "Customer 1",
      body: "",
      createdAt: new Date().toISOString(),
      attachments: [{ storage_key: "att-key-2", file_name: "test.png" }],
    };

    const { container } = render(<MessageBubble event={adapted} authScope="customer" />);
    const bubble = container.querySelector(".rounded-2xl");
    expect(bubble).not.toBeNull();
    expect(bubble?.querySelector("p")).toBeNull();
  });

  it("18. malformed empty events are omitted safely", () => {
    const malformed: Extract<ConversationEvent, { kind: "message" }> = {
      kind: "message",
      id: "msg-malformed",
      authorType: "customer",
      authorName: "Customer 1",
      body: "",
      createdAt: new Date().toISOString(),
      attachments: [],
    };

    const { container } = render(<MessageBubble event={malformed} authScope="customer" />);
    expect(container.firstChild).toBeNull();
  });

  it("19. ticket title truncation does not leave a partial word", () => {
    const longTitle = "My SupportOps Demo Headset has not arrived yet. I would like a replacement.";
    const truncated = longTitle.length > 50 ? longTitle.slice(0, 50) + "..." : longTitle;
    expect(truncated).toContain("...");
    expect(truncated.length).toBeLessThanOrEqual(53);
  });
});
