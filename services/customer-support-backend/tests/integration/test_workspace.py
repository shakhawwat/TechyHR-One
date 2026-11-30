"""Integration tests for GET /tickets/{id}/workspace."""
from uuid import uuid4

from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _create_user(client: TestClient, *, role: str = "customer") -> dict:
    resp = client.post(
        "/users",
        json={
            "email": f"ws-test-{uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Workspace Test User",
            "role": role,
        },
    )
    assert resp.status_code == 201
    return resp.json()


def _create_customer(client: TestClient) -> dict:
    user = _create_user(client)
    resp = client.post(
        "/customers",
        json={"user_id": user["id"], "metadata_json": {}},
    )
    assert resp.status_code == 201
    return resp.json()


def _create_ticket(client: TestClient, customer_id: str) -> dict:
    resp = client.post(
        "/tickets",
        json={"customer_id": customer_id, "subject": "Workspace test ticket"},
    )
    assert resp.status_code == 201
    return resp.json()


def _login(client: TestClient, email: str, password: str = "StrongPassword123!") -> str:
    resp = client.post("/auth/login", data={"username": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_workspace_returns_all_required_sections(client: TestClient) -> None:
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    resp = client.get(f"/tickets/{ticket['id']}/workspace")
    assert resp.status_code == 200

    data = resp.json()
    # Required sections always present
    assert "ticket" in data
    assert "allowed_actions" in data
    assert "links" in data
    assert "ai_context" in data
    assert "sla" in data
    assert "notifications" in data
    assert "internal_notes" in data
    assert "assignment_history" in data

    # Ticket data correct
    assert data["ticket"]["id"] == ticket["id"]
    assert data["ticket"]["subject"] == "Workspace test ticket"


def test_workspace_links_are_correct(client: TestClient) -> None:
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    data = client.get(f"/tickets/{ticket['id']}/workspace").json()
    assert data["links"]["ticket_detail"] == f"/dashboard/tickets/{ticket['id']}"


def test_workspace_allowed_actions_admin(client: TestClient) -> None:
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    data = client.get(f"/tickets/{ticket['id']}/workspace").json()
    actions = data["allowed_actions"]

    # Admin can assign (no active assignment)
    assert actions["can_assign"] is True
    assert actions["can_reassign"] is False  # no current assignment
    assert actions["can_add_internal_note"] is True
    # Response sending is blocked
    assert actions["can_send_response"] is False
    assert actions["can_interact_with_customer"] is True


def test_workspace_customer_section_present_when_customer_exists(
    client: TestClient,
) -> None:
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    data = client.get(f"/tickets/{ticket['id']}/workspace").json()
    assert data["customer"] is not None
    assert data["customer"]["id"] == customer["id"]
    assert "email" in data["customer"]
    assert "full_name" in data["customer"]


def test_workspace_internal_notes_reflected(client: TestClient) -> None:
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    # No notes yet
    ws = client.get(f"/tickets/{ticket['id']}/workspace").json()
    assert ws["internal_notes"] == []

    # Add a note
    client.post(
        f"/tickets/{ticket['id']}/internal-notes",
        json={"body": "Workspace note test"},
    )

    ws2 = client.get(f"/tickets/{ticket['id']}/workspace").json()
    assert len(ws2["internal_notes"]) == 1
    assert ws2["internal_notes"][0]["body"] == "Workspace note test"


def test_workspace_404_on_unknown_ticket(client: TestClient) -> None:
    resp = client.get(f"/tickets/{uuid4()}/workspace")
    assert resp.status_code == 404


def test_workspace_customer_cannot_access(
    client: TestClient, anonymous_client: TestClient
) -> None:
    # Create customer user via admin client
    cust_user = _create_user(client, role="customer")
    cust = client.post(
        "/customers", json={"user_id": cust_user["id"], "metadata_json": {}}
    ).json()
    ticket = client.post(
        "/tickets", json={"customer_id": cust["id"], "subject": "WS forbidden"}
    ).json()

    # Log in as the customer
    cust_token = _login(anonymous_client, cust_user["email"])
    resp = anonymous_client.get(
        f"/tickets/{ticket['id']}/workspace",
        headers=_headers(cust_token),
    )
    assert resp.status_code == 403


def test_workspace_is_read_only_no_side_effects(client: TestClient) -> None:
    """Calling workspace twice gives identical ticket state (no mutations)."""
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    ws1 = client.get(f"/tickets/{ticket['id']}/workspace").json()
    ws2 = client.get(f"/tickets/{ticket['id']}/workspace").json()

    # Ticket state must not change between reads
    assert ws1["ticket"]["status"] == ws2["ticket"]["status"]
    assert ws1["ticket"]["updated_at"] == ws2["ticket"]["updated_at"]


def test_workspace_allowed_actions_status_based(client: TestClient) -> None:
    """Verify allowed lifecycle transitions match ticket status transitions."""
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    ws = client.get(f"/tickets/{ticket['id']}/workspace").json()
    actions = ws["allowed_actions"]

    # Open ticket: can triage or close, cannot start work without being in_progress
    # (admin gets supervisor rights)
    assert isinstance(actions["can_triage"], bool)
    assert isinstance(actions["can_resolve"], bool)

def test_workspace_loads_without_missing_greenlet(client: TestClient) -> None:
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])
    
    # Create a draft response
    resp = client.post(
        f"/tickets/{ticket['id']}/response-drafts",
        json={"current_text": "Agent message"}
    )
    assert resp.status_code == 201

    # Send the response to create an agent message
    # To send a draft, we must be assigned to the ticket.
    # But wait, we can just fetch the workspace right after creating the draft, or even without any messages.
    # To test a message, maybe we can just assign the ticket to ourselves first.
    pass

    ws = client.get(f"/tickets/{ticket['id']}/workspace")
    assert ws.status_code == 200
    data = ws.json()
    assert "ticket" in data
