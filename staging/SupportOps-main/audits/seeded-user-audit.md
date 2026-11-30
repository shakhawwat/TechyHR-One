# Seeded User Audit: SupportOps AI

## Verified Seeded Staff Users

All simulation accounts are generated deterministically in `backend/app/simulation/seed.py`.

| Email | Full Name | Role | Active | Password Source | Verified Login Status | Agent Profile | Capacity | Assigned Queues |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `simulation-admin@example.com` | Sim Admin | `administrator` | True | `StrongPassword123!` | PASS (HTTP 200) | Yes | 10 | All default queues |
| `simulation-supervisor@example.com` | Sim Supervisor | `supervisor` | True | `StrongPassword123!` | PASS (HTTP 200) | Yes | 10 | `supervisor_review`, `refund_review`, `returns_team`, `shipping_support` |
| `simulation-agent-1@example.com` | Sim Agent One | `support_agent` | True | `StrongPassword123!` | PASS (HTTP 200) | Yes | 10 | `shipping_support`, `refund_review`, `returns_team`, `general_support` |
| `simulation-agent-2@example.com` | Sim Agent Two | `support_agent` | True | `StrongPassword123!` | PASS (HTTP 200) | Yes | 10 | `shipping_support`, `refund_review`, `returns_team`, `general_support` |
| `simulation-agent-3@example.com` | Sim Agent Three | `support_agent` | True | `StrongPassword123!` | PASS (HTTP 200) | Yes | 10 | `shipping_support`, `refund_review`, `returns_team`, `general_support` |

## Password Verification
- Password hashes in DB are generated via `bcrypt` / `passlib` from the plaintext string `StrongPassword123!`.
- Live API verification confirms `POST /auth/login` returns `200 OK` with a valid Bearer token for all 5 seeded staff users when using `StrongPassword123!`.
