# Verified Placeholder API Examples

Purpose: provide safe, placeholder-only examples for critical APIs.

Audience: frontend, backend, QA, and technical owners.

Related documents: [README](README.md), [api contract audit](api-contract-audit.md), [authentication](authentication.md).

These examples use fields verified from Pydantic schemas and route definitions. Replace every placeholder before local use. Do not paste real tokens, passwords, customer data, order data, or production URLs.

## POST /auth/login

Schema source: `backend/app/api/v1/auth.py`, `backend/app/schemas/auth.py`.

```bash
curl --fail --silent --show-error \
  -X POST http://127.0.0.1:8000/auth/login \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'username=staff@example.test' \
  --data-urlencode 'password=YOUR_TEST_PASSWORD'
```

Response shape:

```json
{
  "access_token": "REDACTED_BEARER_TOKEN",
  "token_type": "bearer",
  "expires_in": 1800
}
```

## GET /auth/me

```bash
curl --fail --silent --show-error \
  http://127.0.0.1:8000/auth/me \
  -H 'Authorization: Bearer REDACTED_BEARER_TOKEN'
```

## POST /support/requests

Schema source: `backend/app/schemas/support.py`.

```bash
curl --fail --silent --show-error \
  -X POST http://127.0.0.1:8000/support/requests \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: placeholder-idempotency-key-001' \
  -d '{
    "customer_email": "customer@example.test",
    "customer_name": "Example Customer",
    "order_number": "ORDER-PLACEHOLDER",
    "subject": "Package issue",
    "category": "general",
    "message": "Placeholder customer message.",
    "channel": "web",
    "metadata": {},
    "client_request_id": "placeholder-client-request-001"
  }'
```

## POST /customer/portal/claims/exchange

Schema source: `backend/app/schemas/customer_portal.py`.

```bash
curl --fail --silent --show-error \
  -X POST http://127.0.0.1:8000/customer/portal/claims/exchange \
  -H 'Content-Type: application/json' \
  -d '{"token": "REDACTED_CUSTOMER_CLAIM_TOKEN"}'
```

## GET /tickets

Schema source: `backend/app/api/v1/tickets.py`, `backend/app/schemas/ticket.py`.

```bash
curl --fail --silent --show-error \
  'http://127.0.0.1:8000/tickets?page=1&page_size=25&status=in_progress&sort_by=created_at&sort_order=desc' \
  -H 'Authorization: Bearer REDACTED_STAFF_TOKEN'
```

## POST /messages

Schema source: `backend/app/schemas/message.py`.

```bash
curl --fail --silent --show-error \
  -X POST http://127.0.0.1:8000/messages \
  -H 'Authorization: Bearer REDACTED_STAFF_TOKEN' \
  -H 'Content-Type: application/json' \
  -d '{
    "conversation_id": "00000000-0000-0000-0000-000000000000",
    "sender_id": "00000000-0000-0000-0000-000000000001",
    "sender_type": "support_agent",
    "visibility": "customer_visible",
    "content": "Placeholder reply.",
    "model_generated": false,
    "message_metadata": {},
    "attachments": []
  }'
```

## POST /storage/upload

Schema source: `backend/app/api/v1/storage.py`.

```bash
curl --fail --silent --show-error \
  -X POST http://127.0.0.1:8000/storage/upload \
  -H 'Authorization: Bearer REDACTED_TOKEN' \
  -F 'file=@/path/to/local-placeholder-file.txt'
```

## GET /tickets/{ticket_id}/workspace

```bash
curl --fail --silent --show-error \
  http://127.0.0.1:8000/tickets/00000000-0000-0000-0000-000000000010/workspace \
  -H 'Authorization: Bearer REDACTED_STAFF_TOKEN'
```

## POST /ai/tickets/{ticket_id}/process

Schema source: `backend/app/schemas/agent.py`.

```bash
curl --fail --silent --show-error \
  -X POST http://127.0.0.1:8000/ai/tickets/00000000-0000-0000-0000-000000000010/process \
  -H 'Authorization: Bearer REDACTED_SUPERVISOR_TOKEN' \
  -H 'Content-Type: application/json' \
  -d '{
    "conversation_id": "00000000-0000-0000-0000-000000000020",
    "triggering_message_id": "00000000-0000-0000-0000-000000000030",
    "workflow_name": "support_ticket_workflow",
    "workflow_version": "1.0.0"
  }'
```

Workspace AI suggestions are normally read from `GET /tickets/{ticket_id}/workspace` in `ai_context.suggestions` and `response_workflow.ai_suggestions`.

## POST /ai/approvals/{approval_request_id}/approve

Schema source: `backend/app/schemas/agent.py`.

```bash
curl --fail --silent --show-error \
  -X POST http://127.0.0.1:8000/ai/approvals/00000000-0000-0000-0000-000000000040/approve \
  -H 'Authorization: Bearer REDACTED_SUPERVISOR_TOKEN' \
  -H 'Content-Type: application/json' \
  -d '{"reviewer_notes": "Placeholder supervisor review note."}'
```
