# Resolution Confirmation and Feedback Policy

Phase 5 uses existing SupportOps lifecycle architecture. It does not add new
ticket statuses or new AI agents.

## Current behavior discovered

- Tickets become resolved only through lifecycle endpoints/services, not generic
  ticket patching.
- Authorized staff or automated workflow code can propose resolution.
- Before Phase 5, customer confirmation did not exist.
- Before Phase 5, `feedback_state` was set to `requested` immediately on
  resolution, so the customer portal could show CSAT before the customer
  confirmed the issue was actually resolved.
- `CustomerFeedback` is the authoritative CSAT/comment table.
- `CustomerFeedback` already has one row per `(ticket_id, customer_id)` at the
  database level.
- Browser close, chat idle, SSE disconnect, and message generation completion do
  not trigger feedback.

## Chosen workflow

No new ticket status names are introduced.

- `status=resolved` + `feedback_state=eligible`: staff/automation proposed a
  resolution; ask the customer, “Did this resolve your issue?”
- Customer YES: keep `status=resolved`, set `feedback_state=requested`, and show
  CSAT.
- Customer NO: move the ticket back to `in_progress`, set
  `feedback_state=not_requested`, preserve messages and lifecycle history, and
  do not ask for feedback.
- Feedback submitted: create one `CustomerFeedback`, set
  `feedback_state=submitted`, and close with `closure_reason=resolved_confirmed`.
- Feedback declined: set `feedback_state=declined` and close with
  `closure_reason=resolved_confirmed`.
- The automatic “Did this resolve your issue?” prompt is inserted inside the
  lifecycle transaction and does not call the generic message service refresh
  hook, so one logical resolve operation does not trigger a duplicate summary
  generation/Ollama call.

## Feedback states

- `not_requested`: no active feedback prompt.
- `eligible`: resolution confirmation is required.
- `requested`: CSAT is allowed and visible.
- `submitted`: final CSAT exists.
- `declined`: customer chose not to submit CSAT.

## Idempotency

The product policy is one final feedback record per ticket/customer. Duplicate
POSTs return the existing `CustomerFeedback` row instead of creating another
rating.

## Reopen policy

Reopen preserves prior feedback history. Phase 5 does not implement multiple
feedback cycles per ticket. If a ticket was reopened after submitted feedback,
the historical rating/comment remains visible to authorized staff and is not
deleted.

## Deterministic versus LLM responsibilities

The backend deterministically owns resolution truth, feedback eligibility,
closure, reopen, and idempotency. The LLM may phrase customer-safe messages, but
it does not decide whether feedback is allowed, whether the ticket is resolved,
or whether the ticket closes.

## Visibility

- Customers see safe status labels, resolution-confirmation prompt flags,
  feedback prompt flags, and whether feedback already exists.
- Customers do not see CSAT rating/comment payloads after submission, internal
  lifecycle metadata, internal summaries, assignment scoring, or agent-run
  metadata.
- Authorized staff can see `feedback_state` and staff-safe CSAT fields on ticket
  reads/workspace views.
