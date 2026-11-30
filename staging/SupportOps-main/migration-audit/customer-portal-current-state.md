# SupportOps AI Customer Portal Current State

Date: July 18, 2026
Project root: `/home/mithon-hossain/projects/supportops-ai`
Scope: audit only, no implementation

## Executive Summary

SupportOps AI already has the core backend entities needed for a real customer support portal:

- customer accounts
- tickets
- conversations
- messages
- support request intake
- authentication
- ownership-based authorization

The missing piece is not the data model. The missing piece is a dedicated customer-safe contract and UI flow.

Current state:

- Supported: public support intake, authenticated user login, customer ownership checks on generic ticket/conversation/message routes, customer follow-up message creation on an existing conversation
- Partial: customer can technically access some generic APIs if authenticated and if they already know internal IDs
- Missing: customer ticket list/detail pages, customer-scoped ticket APIs, customer-safe message filtering, customer-safe timeline/status mapping, unread/read-state model, secure continuation flow from intake to portal

Bottom line:

- the existing architecture strongly favors `authenticated customer account` as the primary access model
- there is no current evidence of `public ticket access tokens`
- the current `/support` page is still only an intake form, not a continuing customer portal
- generic APIs currently expose too much raw data to be used directly as the final customer portal surface

## Files Audited

Frontend:

- [frontend/src/app/support/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/support/page.tsx:1)
- [frontend/src/app/login/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/login/page.tsx:1)
- [frontend/src/lib/api/client.ts](/home/mithon-hossain/projects/supportops-ai/frontend/src/lib/api/client.ts:1)

Backend:

- [backend/app/api/v1/support.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/support.py:1)
- [backend/app/api/v1/messages.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/messages.py:1)
- [backend/app/api/v1/conversations.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/conversations.py:1)
- [backend/app/api/v1/tickets.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/tickets.py:1)
- [backend/app/api/v1/auth.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/auth.py:1)
- [backend/app/core/authorization.py](/home/mithon-hossain/projects/supportops-ai/backend/app/core/authorization.py:1)
- [backend/app/core/dependencies.py](/home/mithon-hossain/projects/supportops-ai/backend/app/core/dependencies.py:1)
- [backend/app/services/support_request.py](/home/mithon-hossain/projects/supportops-ai/backend/app/services/support_request.py:1)
- [backend/app/services/message.py](/home/mithon-hossain/projects/supportops-ai/backend/app/services/message.py:1)
- [backend/app/services/conversation.py](/home/mithon-hossain/projects/supportops-ai/backend/app/services/conversation.py:1)
- [backend/app/services/ticket.py](/home/mithon-hossain/projects/supportops-ai/backend/app/services/ticket.py:1)
- [backend/app/models/customer.py](/home/mithon-hossain/projects/supportops-ai/backend/app/models/customer.py:1)
- [backend/app/models/conversation.py](/home/mithon-hossain/projects/supportops-ai/backend/app/models/conversation.py:1)
- [backend/app/models/message.py](/home/mithon-hossain/projects/supportops-ai/backend/app/models/message.py:1)
- [backend/app/models/ticket.py](/home/mithon-hossain/projects/supportops-ai/backend/app/models/ticket.py:1)
- [backend/app/schemas/support.py](/home/mithon-hossain/projects/supportops-ai/backend/app/schemas/support.py:1)
- [backend/app/schemas/message.py](/home/mithon-hossain/projects/supportops-ai/backend/app/schemas/message.py:1)

## Current Customer Identification Model

### What exists

- Customer authentication exists through standard user accounts:
  - `POST /auth/login`
  - bearer-token auth via [backend/app/core/dependencies.py](/home/mithon-hossain/projects/supportops-ai/backend/app/core/dependencies.py:1)
- `UserRole.CUSTOMER` is a first-class role in the system.
- `Customer` is linked one-to-one to `User` through `customers.user_id`.
- Ownership checks already exist:
  - `ensure_customer_read_access`
  - `ensure_ticket_read_access`
  - message creation enforcement for customer sender type

### What the intake flow does today

The public intake endpoint `POST /support/requests` is unauthenticated.

Behavior in [backend/app/services/support_request.py](/home/mithon-hossain/projects/supportops-ai/backend/app/services/support_request.py:1):

- looks up a user by `customer_email`
- creates a new `User` with role `customer` if one does not exist
- creates a `Customer` row if needed
- validates the order belongs to that customer
- creates ticket, conversation, and first customer message
- triggers the agent workflow

### Important consequence

The system already creates real customer accounts during intake, but the frontend does not currently continue into an authenticated customer session.

This means:

- intake is public
- ongoing portal access is not yet connected to the created customer account
- there is currently no secure customer continuation flow after submission

## Customer Login Status

### Exists

- A generic login page exists at [frontend/src/app/login/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/login/page.tsx:1)
- The login UX is clearly designed for staff:
  - redirects to `/dashboard`
  - copy says “Internal operations”
  - warns it is for authorized personnel

### Missing

- no customer-specific login page
- no customer portal session handoff after support intake
- no password setup or magic-link flow for customers created implicitly by intake

## Public Ticket Tokens

### Findings

Search/audit found no current model or service for:

- public ticket token
- hashed ticket access token
- ticket-scoped signed portal token
- revocable portal session token

### Conclusion

No public ticket token model exists today.

## Current Frontend Customer Surface

### `/support`

The only customer-facing route found is [frontend/src/app/support/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/support/page.tsx:1).

It currently:

- renders a public intake form
- collects:
  - customer name
  - customer email
  - order number
  - subject
  - category
  - message
- submits `POST /support/requests`
- sends an idempotency key

What it does not do:

- no customer ticket list
- no customer ticket detail page
- no conversation view
- no reply flow
- no redirect into a persistent portal

### Submission result

The intake API already returns:

- `ticket_number`
- `ticket_id`
- `conversation_id`
- `message_id`
- `ticket_status`
- `workflow_status`

But the current support page does not yet turn that into a secure ongoing portal session.

## Current Backend Ticket/Conversation/Message Access

### Tickets

Existing generic routes:

- `GET /tickets/{ticket_id}`
- `GET /tickets/by-number/{ticket_number}`
- `GET /tickets/customer/{customer_id}`

All depend on authenticated user context and ownership checks.

### Conversations

Existing generic routes:

- `GET /conversations/{conversation_id}`
- `GET /conversations/ticket/{ticket_id}`

These also use authenticated ownership checks.

### Messages

Existing generic routes:

- `GET /messages/conversation/{conversation_id}`
- `GET /messages/{message_id}`
- `POST /messages`

Customer message creation is already partly enforced:

- customer must be authenticated
- `sender_type` is forced to `customer`
- `sender_id` is forced to current user
- foreign impersonation is blocked

### Important limitation

These routes are generic shared APIs, not customer-portal-specific APIs.

They currently return raw `MessageRead`, `ConversationRead`, and `TicketRead` objects without a dedicated customer-safe projection layer.

## Customer Ownership Enforcement

### What works today

Ownership checks are structurally correct.

Examples:

- tickets and conversations resolve the related `Customer`
- `ensure_ticket_read_access(current_user, customer)` is applied
- customer can only act as themselves when sending messages

This is a good foundation for a customer portal.

### Security caveat

Some routes are safe only because the caller is authenticated and ownership-checked. They are not yet customer-safe by response shape.

That means:

- access control exists
- response minimization for customers does not yet exist

## Customer Follow-up Messaging

### Current capability

A customer can already create a message on an existing conversation through `POST /messages`.

Current protections:

- ticket ownership is enforced through conversation → ticket → customer resolution
- customer sender spoofing is blocked
- sender type is normalized to `customer`

### Missing behavior for product completeness

The current generic message creation path is not yet enough for the intended customer portal workflow because it does not explicitly provide:

- customer-scoped follow-up endpoint
- safe customer conversation projection
- read/unread state
- customer portal refresh contract
- explicit ticket-safe reopen UX contract

## Message Visibility Separation

### Current message model

`Message` currently has:

- `sender_type`
- `content`
- `redacted_content`
- `model_generated`
- `message_metadata`

### Missing visibility model

There is no explicit field such as:

- `is_customer_visible`
- `visibility_scope`
- `audience`

### Consequence

Customer-visible separation is not guaranteed by the data model itself.

Today, customer-safe filtering appears to rely implicitly on:

- internal notes being stored in a separate table
- drafts being stored separately
- approvals and traces being stored separately

That helps, but it is not sufficient for a mature customer portal because:

- `SYSTEM` messages may not always be customer-safe
- `AI_AGENT` messages may not always be customer-safe
- `message_metadata` may contain internal fields
- raw message list endpoints do not currently filter by audience

### Audit conclusion

Customer-visible message filtering is not explicitly implemented yet.

This is one of the most important backend gaps before launching the portal.

## Internal Data Exposure Risk

### Explicitly separated already

These are already on separate routes/tables and are not part of raw customer messages by default:

- internal notes
- response drafts
- approvals
- traces
- memory analytics
- assignment data

### Still risky through generic APIs

The following raw ticket/message fields are not customer-tailored:

- raw internal status values like `waiting_for_approval`
- ticket priority
- ticket summary/resolution internals
- message metadata
- `model_generated`

Even if not all of these are dangerous, they are not customer-safe by design.

## Ticket Status Exposure

### Current backend ticket status

Internal statuses include:

- `open`
- `triaged`
- `assigned`
- `in_progress`
- `waiting_for_customer`
- `waiting_for_approval`
- `resolved`
- `closed`

### Customer portal gap

There is no current customer-safe status mapper.

So if the frontend used generic `TicketRead` directly, customers could see internal workflow states like:

- `waiting_for_approval`
- `assigned`
- `triaged`

This does not satisfy the product requirement for safe customer-facing labels.

## Unread / Read State

### Findings

No current read-receipt model was found in the audited files for:

- customer conversation read state
- agent conversation read state
- last-read message marker
- unread customer count on tickets

### Conclusion

Unread state is effectively missing as a first-class backend concept.

This is a major gap for:

- “needs response” indicators
- customer unread response indicators
- polling refresh UX

## Ticket Continuation After Intake

### What exists

The intake API returns enough identifiers to continue:

- `ticket_id`
- `ticket_number`
- `conversation_id`

### What does not exist

There is no current secure continuation mechanism such as:

- authenticated auto-login into customer portal
- one-time portal claim token
- secure ticket portal session cookie
- hashed ticket access token

### Product implication

Today the customer can submit a request, but the product does not yet securely bridge them into an ongoing conversation experience.

## Recommended Access Model

### Preferred recommendation

Use `authenticated customer account` as the primary customer access model.

Why:

- the system already creates `UserRole.CUSTOMER` accounts
- ownership checks already exist across ticket/conversation/message APIs
- this is more aligned with the current auth architecture than introducing a parallel public-token system
- it reduces the need for a second authorization path

### Practical caveat

Because public intake currently auto-creates customer accounts with a random password, the product still needs a customer continuation mechanism after intake.

Best likely next step:

- keep customer accounts as the underlying ownership model
- add a secure claim/continuation flow after support intake
- establish a customer session after verification

Examples of acceptable follow-on patterns:

- one-time signed claim token delivered immediately after intake and exchanged for a secure session
- magic-link style portal entry
- verified portal claim flow tied to the new ticket

### Not recommended as the primary path

Do not use plain queryable lookup via:

- ticket number
- email address
- customer ID
- order number

There is no current evidence this would be safe, and it would bypass the existing account ownership model.

## Capability Matrix

- Customer account model exists: `yes`
- Customer login API exists: `yes`
- Customer login UX exists: `staff-oriented only`
- Public support intake exists: `yes`
- Intake creates real ticket/conversation/message workflow: `yes`
- Intake returns ticket identifiers: `yes`
- Customer portal pages exist: `no`
- Customer ticket list page exists: `no`
- Customer ticket detail page exists: `no`
- Customer-safe conversation page exists: `no`
- Customer follow-up endpoint exists in dedicated form: `no`
- Customer follow-up capability exists via generic messages API: `partial`
- Public ticket token model exists: `no`
- Customer-visible message filtering exists explicitly: `no`
- Customer-safe status mapping exists: `no`
- Unread/read state exists: `no`
- Near-real-time customer refresh exists: `no`

## Main Gaps To Address Before Implementation

1. Add a secure continuation/access model from intake into customer portal.
2. Create customer-scoped portal routes and customer-scoped APIs instead of reusing raw generic responses directly.
3. Add explicit customer-visible message filtering.
4. Add customer-safe ticket status mapping.
5. Add read/unread state for both customer and agent views.
6. Add customer ticket list/detail pages and reply composer.
7. Add customer-safe timeline and status update contract.

## Recommended Implementation Starting Point

The safest next implementation path appears to be:

1. Reuse authenticated customer accounts as the canonical ownership model.
2. Add a secure portal-claim/session handoff after `POST /support/requests`.
3. Build dedicated customer endpoints for:
   - ticket list
   - ticket detail
   - customer-visible messages
   - follow-up message creation
4. Add message visibility rules and customer-safe status mapping.
5. Add polling-based refresh and unread state.

## Final Assessment

SupportOps AI does not need a second conversation system for the customer portal.

The core backend building blocks are already present and reasonably well structured. The main missing work is the customer-safe access layer, the customer-safe response model, and the frontend continuation experience after support intake.

The architecture is ready for a `Customer Support Portal & Bidirectional Messaging` phase, but the portal should be built on top of:

- existing customer accounts
- existing tickets
- existing conversations
- existing messages

not on top of a new parallel support-channel model.
