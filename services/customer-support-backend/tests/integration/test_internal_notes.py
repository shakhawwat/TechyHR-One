"""Integration tests for internal notes (GET/POST/PATCH /tickets/{id}/internal-notes)."""
from uuid import uuid4

from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Shared helpers (could be extracted to conftest later)
# ---------------------------------------------------------------------------


def _create_user(client: TestClient, *, role: str = "customer") -> dict:
    resp = client.post(
        "/users",
        json={
            "email": f"note-test-{uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Note Test User",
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
        json={"customer_id": customer_id, "subject": "Note test ticket"},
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


def test_staff_can_list_empty_notes(client: TestClient) -> None:
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])
    resp = client.get(f"/tickets/{ticket['id']}/internal-notes")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0
    assert data["notes"] == []


def test_supervisor_can_create_and_read_note(client: TestClient) -> None:
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    create_resp = client.post(
        f"/tickets/{ticket['id']}/internal-notes",
        json={"body": "Follow-up needed on order status."},
    )
    assert create_resp.status_code == 201
    note = create_resp.json()
    assert note["body"] == "Follow-up needed on order status."
    assert note["ticket_id"] == ticket["id"]
    assert note["is_edited"] is False
    assert note["edited_at"] is None
    assert "author_name" in note
    assert "author_role" in note

    list_resp = client.get(f"/tickets/{ticket['id']}/internal-notes")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1


def test_supervisor_can_edit_any_note(client: TestClient) -> None:
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    note = client.post(
        f"/tickets/{ticket['id']}/internal-notes",
        json={"body": "Original note."},
    ).json()

    update_resp = client.patch(
        f"/tickets/{ticket['id']}/internal-notes/{note['id']}",
        json={"body": "Edited note content."},
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["body"] == "Edited note content."
    assert updated["is_edited"] is True
    assert updated["edited_at"] is not None


def test_customer_cannot_access_notes(
    client: TestClient,
    anonymous_client: TestClient,
) -> None:
    cust_user = _create_user(client, role="customer")
    token = _login(anonymous_client, str(cust_user["email"]))

    cust = client.post(
        "/customers",
        json={"user_id": cust_user["id"], "metadata_json": {}},
    ).json()
    ticket = client.post(
        "/tickets",
        json={"customer_id": cust["id"], "subject": "Cust note test"},
    ).json()

    resp = anonymous_client.get(
        f"/tickets/{ticket['id']}/internal-notes",
        headers=_headers(token),
    )
    assert resp.status_code == 403


def test_agent_can_create_note_on_assigned_ticket(
    client: TestClient, anonymous_client: TestClient
) -> None:
    """Support agent can read/write notes on their assigned ticket."""
    # Use existing admin client for setup
    agent_user = _create_user(client, role="support_agent")
    agent_token = _login(anonymous_client, agent_user["email"])

    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    # Assign ticket to agent via admin
    client.patch(
        f"/tickets/{ticket['id']}",
        json={"assigned_to_id": agent_user["id"]},
    )

    # Agent can create note on their assigned ticket
    resp = anonymous_client.post(
        f"/tickets/{ticket['id']}/internal-notes",
        json={"body": "Agent internal note."},
        headers=_headers(agent_token),
    )
    assert resp.status_code == 201
    assert resp.json()["body"] == "Agent internal note."


def test_agent_cannot_access_notes_on_unassigned_ticket(
    client: TestClient, anonymous_client: TestClient
) -> None:
    agent_user = _create_user(client, role="support_agent")
    agent_token = _login(anonymous_client, agent_user["email"])

    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])
    # Not assigned to this agent

    resp = anonymous_client.post(
        f"/tickets/{ticket['id']}/internal-notes",
        json={"body": "Should fail."},
        headers=_headers(agent_token),
    )
    assert resp.status_code in {400, 403, 422}


def test_note_body_validation(client: TestClient) -> None:
    customer = _create_customer(client)
    ticket = _create_ticket(client, customer["id"])

    # Empty body
    resp = client.post(
        f"/tickets/{ticket['id']}/internal-notes",
        json={"body": ""},
    )
    assert resp.status_code == 422

    # Body too long
    resp = client.post(
        f"/tickets/{ticket['id']}/internal-notes",
        json={"body": "x" * 4001},
    )
    assert resp.status_code == 422


def test_note_on_nonexistent_ticket(client: TestClient) -> None:
    resp = client.post(
        f"/tickets/{uuid4()}/internal-notes",
        json={"body": "Should 404."},
    )
    assert resp.status_code == 404
