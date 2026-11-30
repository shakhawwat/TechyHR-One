from uuid import uuid4

from fastapi.testclient import TestClient

from tests.integration.customer_portal_helpers import customer_portal_headers


PASSWORD = "StrongPassword123!"


def create_user(
    client: TestClient,
    role: str,
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"support-auth-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": "Support Authorization User",
            "role": role,
        },
    )

    assert response.status_code == 201
    return response.json()


def headers_for(
    client: TestClient,
    user: dict[str, object],
) -> dict[str, str]:
    response = client.post(
        "/auth/login",
        data={
            "username": user["email"],
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    return {
        "Authorization": (
            f"Bearer {response.json()['access_token']}"
        ),
    }


def create_context(
    client: TestClient,
):
    customer_user = create_user(client, "customer")

    customer_response = client.post(
        "/customers",
        json={
            "user_id": customer_user["id"],
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
    )

    assert customer_response.status_code == 201
    customer = customer_response.json()

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Authorization test ticket",
            "category": "general",
            "priority": "normal",
        },
    )

    assert ticket_response.status_code == 201
    conversation_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket_response.json()["id"],
            "channel": "web_chat",
        },
    )
    assert conversation_response.status_code == 201

    return customer_user, customer, ticket_response.json(), conversation_response.json()


def test_customer_uses_portal_not_generic_ticket_api(
    client: TestClient,
) -> None:
    user, customer, ticket, conversation = create_context(client)
    headers = headers_for(client, user)
    portal_headers = customer_portal_headers(
        client,
        customer_id=customer["id"],
        ticket_id=ticket["id"],
        conversation_id=conversation["id"],
    )

    get_response = client.get(
        f"/tickets/{ticket['id']}",
        headers=headers,
    )
    portal_response = client.get(
        f"/customer/tickets/{ticket['id']}",
        headers=portal_headers,
    )

    update_response = client.patch(
        f"/tickets/{ticket['id']}",
        headers=headers,
        json={
            "subject": "Customer should not update tickets",
        },
    )

    assert get_response.status_code == 403
    assert portal_response.status_code == 200
    portal_payload = portal_response.json()
    assert "internal_ai_summary" not in portal_payload
    assert "assignment_method" not in portal_payload
    assert "required_support_role" not in portal_payload
    assert "sla_due_at" not in portal_payload
    assert "closure_reason" not in portal_payload
    assert update_response.status_code == 403


def test_customer_cannot_use_generic_ticket_create_path(
    client: TestClient,
) -> None:
    first_user, first_customer, _, _ = create_context(client)

    headers = headers_for(client, first_user)

    response = client.post(
        "/tickets",
        headers=headers,
        json={
            "customer_id": first_customer["id"],
            "subject": "Unauthorized ticket",
            "category": "general",
            "priority": "urgent",
            "required_support_role": "supervisor",
            "created_by_source": "agent_workflow",
        },
    )

    assert response.status_code == 403


def test_staff_generic_ticket_access_remains_available(
    client: TestClient,
) -> None:
    _, _, ticket, _ = create_context(client)

    response = client.get(f"/tickets/{ticket['id']}")

    assert response.status_code == 200
    assert response.json()["id"] == ticket["id"]


def test_support_agent_updates_only_assigned_ticket(
    client: TestClient,
) -> None:
    _, _, ticket, _ = create_context(client)
    agent = create_user(client, "support_agent")
    headers = headers_for(client, agent)

    before_assignment = client.patch(
        f"/tickets/{ticket['id']}",
        headers=headers,
        json={
            "subject": "Unassigned agent should not update ticket",
        },
    )

    assert before_assignment.status_code == 403

    assignment_response = client.patch(
        f"/tickets/{ticket['id']}",
        json={
            "assigned_to_id": agent["id"],
        },
    )

    assert assignment_response.status_code == 200

    after_assignment = client.patch(
        f"/tickets/{ticket['id']}",
        headers=headers,
        json={
            "subject": "Assigned agent may update ticket",
        },
    )

    assert after_assignment.status_code == 200


def test_support_agent_cannot_assign_ticket(
    client: TestClient,
) -> None:
    _, _, ticket, _ = create_context(client)

    first_agent = create_user(client, "support_agent")
    second_agent = create_user(client, "support_agent")

    client.patch(
        f"/tickets/{ticket['id']}",
        json={
            "assigned_to_id": first_agent["id"],
        },
    )

    headers = headers_for(client, first_agent)

    response = client.patch(
        f"/tickets/{ticket['id']}",
        headers=headers,
        json={
            "assigned_to_id": second_agent["id"],
        },
    )

    assert response.status_code == 403
