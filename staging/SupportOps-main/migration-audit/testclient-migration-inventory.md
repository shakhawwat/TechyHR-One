| test file | test count | fixture used | DB-backed | auth-dependent | needs async conversion | priority | status |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `backend/tests/integration/test_support_requests.py` | 3 | `async_client` | yes | yes | completed for support workflow | highest | migrated and passing |
| `backend/tests/integration/test_async_client_smoke.py` | 1 | `async_anonymous_client` | no | no | completed for harness validation | highest | migrated and passing |
| `backend/tests/integration/test_approvals.py` | 16 | `client` (`TestClient`) | yes | yes | yes | high | passing on sync fixture; migrate next if sync path regresses |
| `backend/tests/integration/test_agent_runs.py` | 15 | `client` (`TestClient`) | yes | yes | yes | high | passing on sync fixture; migrate after approvals |
| `backend/tests/integration/test_assignments.py` | 8 | `client` (`TestClient`) | yes | yes | yes | high | passing on sync fixture |
| `backend/tests/integration/test_ticket_lifecycle.py` | 5 | `client` (`TestClient`) | yes | yes | yes | high | passing on sync fixture |
| `backend/tests/integration/test_ticket_trace_context.py` | 3 | `client` via approval seeding helpers | yes | yes | likely | high | passing indirectly through sync approval helpers |
| `backend/tests/integration/test_tickets.py` | 5 | `client` (`TestClient`) | yes | yes | yes | medium | passing on sync fixture |
| `backend/tests/integration/test_notifications.py` | 5 | `client` (`TestClient`) | yes | yes | yes | medium | passing on sync fixture |
| `backend/tests/integration/test_messages.py` | 6 | `client` (`TestClient`) | yes | yes | yes | medium | passing on sync fixture |
| `backend/tests/integration/test_conversations.py` | 4 | `client` (`TestClient`) | yes | yes | yes | medium | passing on sync fixture |
| `backend/tests/integration/test_orders.py` | 5 | `client` (`TestClient`) | yes | yes | yes | medium | passing on sync fixture |
| `backend/tests/integration/test_customers.py` | 4 | `client` (`TestClient`) | yes | yes | yes | medium | passing on sync fixture |
| `backend/tests/integration/test_users.py` | 3 | `client` (`TestClient`) | yes | yes | yes | medium | passing on sync fixture |
| `backend/tests/integration/test_customer_order_authorization.py` | 4 | `client` (`TestClient`) | yes | yes | yes | medium | passing on sync fixture |
| `backend/tests/integration/test_support_authorization.py` | 4 | `client` (`TestClient`) | yes | yes | yes | medium | passing on sync fixture |
| `backend/tests/integration/test_authorization.py` | 4 | `client`, `anonymous_client` (`TestClient`) | yes | mixed | yes | medium | passing on sync fixture |
| `backend/tests/integration/test_auth.py` | 5 | `client`, `anonymous_client` (`TestClient`) | yes | mixed | partial | low | passing on sync fixture |
| `backend/tests/integration/test_memory.py` | 1 | `client` (`TestClient`) | yes | yes | probably not urgent | low | passing on sync fixture |
| `backend/tests/integration/test_knowledge.py` | 10 | `client` (`TestClient`) | yes | yes | yes | low | passing on sync fixture |

Notes:

- This inventory focuses on integration tests that still hit live ASGI routes.
- Helper-only files such as `backend/tests/conftest.py` and `backend/tests/integration/return_replacement_helpers.py` are intentionally omitted from the table.
- On Friday, July 17, 2026, the full backend suite still passed with these synchronous fixtures present, so migration priority is based on support-workflow risk rather than current red status.
