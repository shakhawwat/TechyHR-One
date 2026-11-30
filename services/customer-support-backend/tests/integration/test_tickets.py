from uuid import uuid4

from fastapi.testclient import TestClient


def create_user(
    client: TestClient,
    *,
    role: str = "customer",
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"ticket-user-{uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Ticket Test User",
            "role": role,
        },
    )

    assert response.status_code == 201
    return response.json()


def create_customer(
    client: TestClient,
) -> dict[str, object]:
    user = create_user(client)

    response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
    )

    assert response.status_code == 201
    return response.json()


def test_create_get_list_and_update_ticket(
    client: TestClient,
) -> None:
    customer = create_customer(client)
    support_agent = create_user(
        client,
        role="support_agent",
    )

    create_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "My order has not arrived",
            "category": "shipping",
            "priority": "high",
        },
    )

    assert create_response.status_code == 201

    ticket = create_response.json()

    assert ticket["customer_id"] == customer["id"]
    assert ticket["ticket_number"].startswith("TKT-")
    assert ticket["subject"] == "My order has not arrived"
    assert ticket["summary"] is None
    assert ticket["status"] == "open"
    assert ticket["priority"] == "high"
    assert ticket["category"] == "shipping"
    assert ticket["assigned_to_id"] is None
    assert ticket["resolved_at"] is None
    assert ticket["closed_at"] is None

    ticket_id = ticket["id"]
    ticket_number = ticket["ticket_number"]

    get_response = client.get(
        f"/tickets/{ticket_id}",
    )

    assert get_response.status_code == 200
    assert get_response.json()["id"] == ticket_id

    number_response = client.get(
        f"/tickets/by-number/{ticket_number}",
    )

    assert number_response.status_code == 200
    assert number_response.json()["id"] == ticket_id

    list_response = client.get(
        f"/tickets/customer/{customer['id']}",
    )

    assert list_response.status_code == 200
    assert len(list_response.json()) == 1
    assert list_response.json()[0]["id"] == ticket_id

    update_response = client.patch(
        f"/tickets/{ticket_id}",
        json={
            "assigned_to_id": support_agent["id"],
            "summary": (
                "Carrier tracking has not changed for five days."
            ),
            "priority": "urgent",
        },
    )

    assert update_response.status_code == 200

    updated_ticket = update_response.json()

    assert updated_ticket["assigned_to_id"] == support_agent["id"]
    assert updated_ticket["status"] == "open"
    assert updated_ticket["priority"] == "urgent"
    assert updated_ticket["summary"] == (
        "Carrier tracking has not changed for five days."
    )

    bypass_response = client.patch(
        f"/tickets/{ticket_id}",
        json={"status": "closed"},
    )
    assert bypass_response.status_code == 422


def test_resolve_close_and_reopen_ticket(
    client: TestClient,
) -> None:
    customer = create_customer(client)

    create_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Refund status request",
            "category": "refund",
            "priority": "normal",
        },
    )

    assert create_response.status_code == 201
    ticket_id = create_response.json()["id"]

    triage_response = client.post(f"/tickets/{ticket_id}/triage")
    assert triage_response.status_code == 200

    resolve_response = client.post(
        f"/tickets/{ticket_id}/resolve",
        json={
            "resolution_code": "answered",
            "resolution_summary": "Customer question answered.",
        },
    )

    assert resolve_response.status_code == 200
    resolved_transition = resolve_response.json()
    assert resolved_transition["changed"] is True
    assert resolved_transition["previous_status"] == "triaged"
    assert resolved_transition["current_status"] == "resolved"
    assert resolved_transition["event"]["event_type"] == "resolved"
    assert resolved_transition["ticket"]["status"] == "resolved"
    assert resolved_transition["ticket"]["resolved_at"] is not None
    assert resolved_transition["ticket"]["closed_at"] is None

    close_response = client.post(
        f"/tickets/{ticket_id}/close",
        json={
            "closure_reason": "resolved_confirmed",
        },
    )

    assert close_response.status_code == 200
    closed_transition = close_response.json()
    assert closed_transition["changed"] is True
    assert closed_transition["previous_status"] == "resolved"
    assert closed_transition["current_status"] == "closed"
    assert closed_transition["event"]["event_type"] == "closed"
    assert closed_transition["ticket"]["status"] == "closed"
    assert closed_transition["ticket"]["resolved_at"] is not None
    assert closed_transition["ticket"]["closed_at"] is not None

    reopen_response = client.post(
        f"/tickets/{ticket_id}/reopen",
        json={
            "reason": "Customer replied after closure.",
        },
    )

    assert reopen_response.status_code == 200
    reopened_transition = reopen_response.json()
    assert reopened_transition["changed"] is True
    assert reopened_transition["previous_status"] == "closed"
    assert reopened_transition["current_status"] == "open"
    assert reopened_transition["event"]["event_type"] == "reopened"
    assert reopened_transition["ticket"]["status"] == "open"
    assert reopened_transition["ticket"]["resolved_at"] is None
    assert reopened_transition["ticket"]["closed_at"] is None

    history_response = client.get(f"/tickets/{ticket_id}/lifecycle/history")
    assert history_response.status_code == 200
    event_types = [
        event["event_type"]
        for event in history_response.json()
    ]
    assert event_types.count("triaged") == 1
    assert event_types.count("resolved") == 1
    assert event_types.count("closed") == 1
    assert event_types.count("reopened") == 1


def test_customer_cannot_be_ticket_assignee(
    client: TestClient,
) -> None:
    customer = create_customer(client)
    customer_user = create_user(client)

    create_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Unable to update delivery address",
            "category": "order",
            "priority": "normal",
        },
    )

    assert create_response.status_code == 201
    ticket_id = create_response.json()["id"]

    assignment_response = client.patch(
        f"/tickets/{ticket_id}",
        json={
            "assigned_to_id": customer_user["id"],
        },
    )

    assert assignment_response.status_code == 422
    assert assignment_response.json() == {
        "detail": "Tickets can only be assigned to active staff in this tenant.",
    }


def test_ticket_for_missing_customer_returns_404(
    client: TestClient,
) -> None:
    response = client.post(
        "/tickets",
        json={
            "customer_id": str(uuid4()),
            "subject": "Missing customer ticket",
            "category": "general",
            "priority": "normal",
        },
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Customer not found.",
    }


def test_missing_ticket_returns_404(
    client: TestClient,
) -> None:
    response = client.get(
        f"/tickets/{uuid4()}",
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Ticket not found.",
    }
