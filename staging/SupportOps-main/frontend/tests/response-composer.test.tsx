import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { ResponseComposer } from "../src/components/workspace/response-composer";
import * as apiClient from "../src/lib/api/client";
import { ApiError } from "../src/lib/api/errors";
import type { TicketResponseDraft, WorkspaceResponseWorkflow } from "../src/types/domain";

vi.mock("../src/lib/api/client", () => ({
  createResponseDraft: vi.fn(),
  updateResponseDraft: vi.fn(),
  validateResponseDraft: vi.fn(),
  discardResponseDraft: vi.fn(),
  sendResponseDraft: vi.fn(),
}));

describe("ResponseComposer", () => {
  const defaultWorkflow: WorkspaceResponseWorkflow = {
    ai_suggestion: "",
    active_draft: null,
    validation: null,
    send_block_reason: null,
    can_create_draft: true,
    can_edit_draft: true,
    can_validate: true,
    can_send: true,
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  const draft = (overrides: Partial<TicketResponseDraft>): TicketResponseDraft =>
    ({
      id: "d1",
      ticket_id: "t1",
      author_user_id: "u1",
      current_text: "",
      original_ai_text: "",
      status: "draft",
      source_agent_run_id: null,
      sent_message_id: null,
      sent_at: null,
      version: 1,
      created_at: "2026-07-25T00:00:00Z",
      updated_at: "2026-07-25T00:00:00Z",
      ...overrides,
    }) as TicketResponseDraft;

  it("empty string keeps send disabled and does not invoke API", async () => {
    const onDraftChanged = vi.fn();
    render(<ResponseComposer ticketId="t1" workflow={defaultWorkflow} onDraftChanged={onDraftChanged} />);
    
    const sendButton = screen.getByText("Send to Customer");
    expect(sendButton).toBeDisabled();
    fireEvent.click(sendButton);
    
    expect(apiClient.createResponseDraft).not.toHaveBeenCalled();
    expect(apiClient.sendResponseDraft).not.toHaveBeenCalled();
  });

  it("unhandled api error formats fallback message", async () => {
    const onDraftChanged = vi.fn();
    vi.mocked(apiClient.createResponseDraft).mockRejectedValue(new ApiError(500, "server_error", "Internal server error"));
    
    render(<ResponseComposer ticketId="t1" workflow={defaultWorkflow} onDraftChanged={onDraftChanged} />);
    
    const textarea = screen.getByPlaceholderText("Type a response to the customer...");
    fireEvent.change(textarea, { target: { value: "Hello" } });
    
    const sendButton = screen.getByText("Send to Customer");
    fireEvent.click(sendButton);
    
    await waitFor(() => {
      expect(screen.getByText("Internal server error")).toBeInTheDocument();
    });
  });

  it("422 exposes inline specific rule violations", async () => {
    const onDraftChanged = vi.fn();
    
    const apiError = new ApiError(422, "draft_validation_failed", "Validation failed", {
      errors: [
        { code: "unsupported_refund_execution", message: "Cannot execute refund" }
      ]
    });
    vi.mocked(apiClient.createResponseDraft).mockResolvedValue(draft({ version: 1 }));
    vi.mocked(apiClient.sendResponseDraft).mockRejectedValue(apiError);
    
    render(<ResponseComposer ticketId="t1" workflow={defaultWorkflow} onDraftChanged={onDraftChanged} />);
    
    const textarea = screen.getByPlaceholderText("Type a response to the customer...");
    fireEvent.change(textarea, { target: { value: "Refund processed" } });
    
    const sendButton = screen.getByText("Send to Customer");
    fireEvent.click(sendButton);
    
    await waitFor(() => {
      expect(screen.getByText("Cannot execute refund")).toBeInTheDocument();
    });
  });

  it("save and send disable correctly based on state", async () => {
    const workflow = {
      ...defaultWorkflow,
      send_block_reason: "Blocked by safety",
      active_draft: draft({ id: "d1", version: 1, current_text: "blocked msg" })
    };
    
    render(<ResponseComposer ticketId="t1" workflow={workflow} onDraftChanged={vi.fn()} />);
    
    const sendButton = screen.getByText("Send to Customer");
    expect(sendButton).toBeDisabled();
    
    const textarea = screen.getByPlaceholderText("Type a response to the customer...");
    fireEvent.change(textarea, { target: { value: "A new valid message" } });
    
    expect(sendButton).not.toBeDisabled();
  });
});
