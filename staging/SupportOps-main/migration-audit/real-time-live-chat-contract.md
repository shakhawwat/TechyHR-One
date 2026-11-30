# Real-Time Live Chat Contract

Date: 2026-07-23 00:24:40 +06
Project root: `/home/mithon-hossain/projects/supportops-ai`
Scope: architecture and contract only, no production implementation

## Current Polling Architecture

Customer portal:
- `/support/tickets` reads `GET /customer/tickets` and polls every 15 seconds.
- `/support/tickets/[ticketId]` reads `GET /customer/tickets/{ticket_id}` and `GET /customer/tickets/{ticket_id}/messages`; both poll every 10 seconds.
- Customer follow-up posts to `POST /customer/tickets/{ticket_id}/messages`, then invalidates customer ticket list/detail/message queries.

Agent dashboard:
- `/dashboard/tickets` reads `GET /tickets`; `needs_agent_response` is derived from customer-visible message order in `TicketQueryService`.
- `/dashboard/tickets/[ticketId]/workspace` reads `GET /tickets/{ticket_id}/workspace` and polls every 60 seconds.
- Agent response sending goes through response draft APIs and `POST /tickets/{ticket_id}/response-drafts/{draft_id}/send`, then the workspace refetches.

There is no current WebSocket, SSE, Redis publish, or Redis subscribe path.

## Recommended Transport

Use Server-Sent Events (SSE) for the first implementation slice.

Reason:
- Mutations already happen over HTTP and should remain there for idempotency, validation, authorization, and auditability.
- First-slice real-time needs are one-way committed-state notifications from server to browser.
- SSE has native browser reconnect behavior and simpler operational behavior than WebSockets.
- SSE works well with Redis pub/sub fan-out and React Query invalidation.
- WebSockets can be added later for typing, presence, or richer bidirectional session semantics.

Do not choose WebSockets first merely because the phase is called live chat.

## Event Publication Boundary

Create a small backend service boundary, for example:

```text
RealtimeEventPublisher.publish_message_committed(...)
```

It should be called only after the database transaction that creates the message has successfully committed.

Current commit points:
- `MessageService.create_message()` commits customer/generic message creation.
- `post_customer_follow_up()` creates a customer message, may mutate lifecycle/memory, then commits at the route level.
- `TicketResponseDraftService.send_draft()` creates the support-agent message and commits at the end of the send transaction.

First implementation should avoid publishing inside `MessageRepository.create()` because that layer flushes before commit and does not know final transaction success.

Recommended first-slice placement:
- Publish after `await session.commit()` in `post_customer_follow_up()`.
- Publish after `await self.session.commit()` in `TicketResponseDraftService.send_draft()`.
- For generic `POST /messages`, either publish after `MessageService.create_message()` returns, or refactor `MessageService.create_message()` to optionally return a post-commit event descriptor.

## Redis Channel Design

Redis is already available through `app.core.redis.redis_client`, configured by `settings.redis_url`, health-checked by `/health`, and closed during FastAPI lifespan shutdown.

Use Redis pub/sub for ephemeral fan-out:

```text
supportops:realtime:ticket:{ticket_id}
supportops:realtime:conversation:{conversation_id}
supportops:realtime:staff
```

Minimal first slice can publish one event to the ticket channel:

```text
supportops:realtime:ticket:{ticket_id}
```

The SSE endpoint can subscribe per authorized connection to the ticket channel. Staff inbox/list pages can later subscribe to broader staff or queue channels if needed.

## Connection Authorization

Customer connections:
- Endpoint shape: `GET /customer/tickets/{ticket_id}/events`.
- Require the existing customer portal bearer token.
- Resolve current user via the existing auth dependency.
- Require `UserRole.CUSTOMER`.
- Reuse customer ownership logic equivalent to `_resolve_customer_ticket()`.
- Subscribe only to that ticket's channel.

Staff connections:
- Endpoint shape: `GET /tickets/{ticket_id}/events` or `GET /realtime/tickets/{ticket_id}`.
- Require normal dashboard bearer token.
- Reuse `ensure_ticket_read_access()` for supervisors/admins.
- For support agents, enforce assignment-based access consistently with the workspace/ticket query rules.
- Subscribe only to tickets the current staff user may read.

Do not authorize based only on a client-provided topic name.

## Customer Event Contract

Customer SSE payload should contain only refetch hints:

```json
{
  "event_id": "uuid",
  "event_type": "message.committed",
  "ticket_id": "uuid",
  "conversation_id": "uuid",
  "message_id": "uuid",
  "occurred_at": "2026-07-23T00:00:00Z"
}
```

Customer-safe constraints:
- Emit customer events only for messages with `visibility = customer_visible`.
- Do not include message content in the SSE payload.
- Do not include sender IDs, internal sender type enums, message metadata, draft IDs, agent-run IDs, approval IDs, risk fields, trace IDs, memory IDs, or raw ticket status.
- Customer client should refetch `GET /customer/tickets/{ticket_id}`, `GET /customer/tickets/{ticket_id}/messages`, and optionally `GET /customer/tickets`.

## Staff Event Contract

Staff SSE payload can use the same minimal refetch hint:

```json
{
  "event_id": "uuid",
  "event_type": "message.committed",
  "ticket_id": "uuid",
  "conversation_id": "uuid",
  "message_id": "uuid",
  "occurred_at": "2026-07-23T00:00:00Z"
}
```

Staff may receive customer-visible and staff-only message committed events if authorized for the ticket. For first slice, publishing only customer-visible conversation changes is enough to support live customer-agent messaging.

Staff client should invalidate/refetch:
- `["workspace", ticketId]`
- `["tickets"]`
- ticket detail/context/timeline queries if those pages subscribe later

## Reconnect And Replay Strategy

First slice:
- SSE reconnects automatically.
- On connection open, immediately send a lightweight `connected` event.
- On reconnect, client refetches the relevant HTTP queries.
- Keep polling as fallback, so missed pub/sub events are recovered by HTTP state reads.

Redis pub/sub is not durable. Do not claim guaranteed replay from Redis pub/sub alone.

Future durable replay:
- Add an event log table or Redis Stream only if product requirements need exact missed-event replay.
- Support `Last-Event-ID` by returning events after the last persisted event id.

## Polling Fallback

Keep existing polling in the first slice:
- Customer ticket detail/messages: keep 10-second polling.
- Customer ticket list: keep 15-second polling.
- Agent workspace: keep 60-second polling.

When SSE is connected and stable, frontend can lengthen polling intervals later, but first implementation should not remove polling.

## First Implementation Slice

Backend:
- Add a `RealtimeEventPublisher` service using `app.core.redis.redis_client.publish()`.
- Add a minimal SSE route for customer ticket events.
- Add a minimal SSE route for staff ticket events.
- Publish `message.committed` after successful commits in:
  - customer follow-up route
  - response draft send service
  - generic message creation path if still used for live replies
- Use only refetch-hint payloads.
- Add tests for post-commit publication, no pre-commit publication, customer ownership filtering, staff assignment authorization, and customer-visible filtering.

Frontend:
- Add a small SSE subscription helper or hook, for example `useTicketEvents(ticketId, scope)`.
- Customer ticket detail subscribes and invalidates customer detail/message/list queries on `message.committed`.
- Agent workspace subscribes and invalidates `["workspace", ticketId]` and `["tickets"]`.
- Keep existing polling as fallback.
- Add unit tests for query invalidation and E2E coverage for reduced-latency update after customer/agent messages.

Minimal files likely to change:
- `backend/app/core/redis.py`
- `backend/app/api/v1/customer_portal.py`
- `backend/app/api/v1/tickets.py` or a new `backend/app/api/v1/realtime.py`
- `backend/app/services/ticket_response_draft.py`
- `backend/app/services/message.py`
- new backend realtime publisher/service module
- backend route/service tests
- `frontend/src/lib/api/client.ts` or new `frontend/src/lib/realtime.ts`
- `frontend/src/app/support/tickets/[ticketId]/page.tsx`
- `frontend/src/app/dashboard/tickets/[ticketId]/workspace/page.tsx`
- frontend unit and E2E tests

## Deferred Capabilities

Safe to defer:
- presence
- typing indicators
- read receipts
- delivery receipts
- WebSocket bidirectional sessions
- durable replay
- queue-wide staff event streams
- multi-tenant topic partitioning

These require additional semantics and privacy rules beyond committed message notification.

## Security Risks

- Publishing before commit can notify clients about state that later rolls back.
- Customer events must never include message content or internal metadata.
- Customer subscriptions must be ownership-checked per ticket.
- Staff subscriptions must enforce assignment/supervisor authorization per ticket.
- Topic names must be server-derived, not accepted blindly from clients.
- Redis pub/sub is ephemeral; missed events must be recovered through HTTP refetch.
- Customer-visible filtering must be applied before publishing to customer channels.
- SSE token handling should avoid placing long-lived bearer tokens in query strings if possible; prefer existing Authorization header support where the client/runtime allows it, or short-lived connection tokens if browser `EventSource` header limitations block that.

## Test Strategy

Backend:
- Unit test event payload construction and redaction.
- Integration test customer event auth: owner allowed, other customer rejected.
- Integration test staff event auth: assigned agent allowed, unassigned agent rejected, supervisor/admin allowed.
- Test customer channel suppresses `staff_only` messages.
- Test publisher is called only after successful commit for customer follow-up and draft send.
- Test rollback path does not publish.

Frontend:
- Unit test SSE hook invalidates the correct React Query keys.
- E2E test customer sends follow-up and agent workspace updates without waiting for full polling interval.
- E2E test agent sends response and customer page updates without waiting for full polling interval.
- E2E test disconnected SSE still recovers via polling.

## Exact Next Step

Implement the first backend SSE slice:

```text
Add a post-commit RealtimeEventPublisher and customer/staff ticket SSE endpoints that emit minimal message.committed refetch-hint events over Redis pub/sub.
```
