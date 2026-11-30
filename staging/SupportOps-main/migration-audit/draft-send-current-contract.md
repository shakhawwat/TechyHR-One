# Current Draft and Send Contract Audit

## Current AI Draft Source
Currently, when an AI agent generates a response, it stores the content in the `draft_content` field of the `ApprovalRequest` when approval is required, or it generates it directly in the `AgentRun` or as a `Message` directly.

## Approval Behavior
When a supervisor approves an `ApprovalRequest` via `ApprovalService.approve`, the following happens automatically:
1. The approval status is updated to `APPROVED`.
2. A customer-visible `Message` is immediately created using the `draft_content` of the `ApprovalRequest`. The sender is marked as `MessageSenderType.AI_AGENT`.
3. The `AgentRun` status is updated to `COMPLETED`.
4. The ticket lifecycle is updated via `TicketLifecycleService.handle_approval_reviewed`.
5. A trace event is recorded for `approval_completed`.

## Message Behavior
Messages are currently persisted in the `Message` model and the `messages` table. They have a `sender_type` enum which includes `AI_AGENT`. Creating a customer-visible message is currently intertwined directly with the approval step, rather than being an explicit "send" action by the human agent following the approval.

## Safety Behavior
Safety validation is located in `app/services/draft_validation.py` inside `DraftValidationService`. It uses regex patterns (`UNSUPPORTED_ACTION_PATTERNS`, `FORBIDDEN_INTERNAL_PHRASES`, `REFUND_EXECUTION_PATTERNS`, etc.) and a `DraftEvidence` object to block ungrounded claims. This validation will need to be explicitly exposed via a new API for the agent response composer.

## Lifecycle Behavior
The lifecycle progresses automatically in `ApprovalService.approve` (calling `handle_approval_reviewed`). If we decouple sending from approval, the approval itself should only authorize the recommendation, and the final lifecycle transition (e.g., `WAITING_FOR_CUSTOMER` or `RESOLVED`) should happen when the human agent explicitly sends the response.

## Required Changes
1. **Decouple Approval from Send**: Modify `ApprovalService.approve` so it updates the approval request and `AgentRun`, but does NOT automatically create the `Message` or execute the final lifecycle transition. 
2. **TicketResponseDraft Model**: Introduce a `TicketResponseDraft` model to manage the mutable response draft authored by the human agent based on the AI's original draft.
3. **Draft Services and APIs**: Create endpoints for human agents to explicitly fetch, modify, validate, discard, and finally **send** this draft.
4. **Validation Contract**: Expose a validation route that uses `DraftValidationService` to check the agent's edited draft before it can be sent.
5. **Approval Gating**: Ensure the new `send` API checks the `ApprovalStatus` of the underlying `AgentRun`/`ApprovalRequest` before allowing the draft to be converted into a `Message`.
6. **Workspace Extension**: The `GET /tickets/{ticket_id}/workspace` response needs to include `response_workflow` containing the active draft and send eligibility.
