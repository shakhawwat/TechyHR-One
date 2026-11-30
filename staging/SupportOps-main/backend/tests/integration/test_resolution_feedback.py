from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from tests.integration.customer_portal_helpers import customer_portal_access_token


PASSWORD = "StrongPassword123!"


def create_user(client: TestClient, *, role: str = "customer") -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"phase5-{role}-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": f"Phase5 {role.title()}",
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.json()


def login_as(client: TestClient, user: dict[str, object]) -> str:
    response = client.post(
        "/auth/login",
        data={"username": user["email"], "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def post_as(
    client: TestClient,
    token: str,
    url: str,
    *,
    json: dict[str, object] | None = None,
):
    original = client.headers.get("Authorization")
    client.headers.update({"Authorization": f"Bearer {token}"})
    try:
        return client.post(url, json=json)
    finally:
        if original is None:
            client.headers.pop("Authorization", None)
        else:
            client.headers.update({"Authorization": original})


def get_as(client: TestClient, token: str, url: str):
    original = client.headers.get("Authorization")
    client.headers.update({"Authorization": f"Bearer {token}"})
    try:
        return client.get(url)
    finally:
        if original is None:
            client.headers.pop("Authorization", None)
        else:
            client.headers.update({"Authorization": original})


def create_customer_ticket(client: TestClient) -> dict[str, object]:
    user = create_user(client, role="customer")
    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"PHASE5-{uuid4()}",
            "metadata_json": {},
        },
    )
    assert customer_response.status_code == 201
    customer = customer_response.json()
    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Phase 5 feedback ticket",
            "description": "The replacement charger did not arrive.",
            "category": "shipping",
            "priority": "normal",
        },
    )
    assert ticket_response.status_code == 201
    ticket = ticket_response.json()
    conversation_response = client.post(
        "/conversations",
        json={"ticket_id": ticket["id"], "channel": "web_chat"},
    )
    assert conversation_response.status_code == 201
    conversation = conversation_response.json()
    customer_token = customer_portal_access_token(
        client,
        customer_id=customer["id"],
        ticket_id=ticket["id"],
        conversation_id=conversation["id"],
    )
    return {
        "user": user,
        "customer": customer,
        "customer_token": customer_token,
        "ticket": ticket,
        "conversation": conversation,
    }


def resolve_ticket(client: TestClient, ticket_id: str) -> dict[str, object]:
    triage = client.post(f"/tickets/{ticket_id}/triage")
    assert triage.status_code == 200
    response = client.post(
        f"/tickets/{ticket_id}/resolve",
        json={
            "resolution_code": "answered",
            "resolution_summary": "Provided the shipment update safely.",
        },
    )
    assert response.status_code == 200
    return response.json()


def test_resolved_ticket_requests_confirmation_not_feedback(client: TestClient) -> None:
    bundle = create_customer_ticket(client)
    result = resolve_ticket(client, bundle["ticket"]["id"])

    assert result["current_status"] == "resolved"
    assert result["ticket"]["feedback_state"] == "eligible"

    detail = get_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}",
    )
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["safe_status_code"] == "resolution_proposed"
    assert payload["safe_status_label"] == "Resolution proposed"
    assert payload["resolution_confirmation_required"] is True
    assert payload["feedback_requested"] is False
    assert payload["has_feedback"] is False


def test_open_ticket_cannot_receive_feedback(client: TestClient) -> None:
    bundle = create_customer_ticket(client)

    response = post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/feedback",
        json={"rating": 5, "comment": "Too early."},
    )

    assert response.status_code == 400


def test_customer_yes_confirmation_requests_feedback(client: TestClient) -> None:
    bundle = create_customer_ticket(client)
    resolve_ticket(client, bundle["ticket"]["id"])

    response = post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/resolution-confirmation",
        json={"resolved": True},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["safe_status_code"] == "resolved"
    assert payload["feedback_state"] == "requested"
    detail = get_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}",
    ).json()
    assert detail["resolution_confirmation_required"] is False
    assert detail["feedback_requested"] is True


def test_customer_no_confirmation_reopens_without_feedback(client: TestClient) -> None:
    bundle = create_customer_ticket(client)
    resolve_ticket(client, bundle["ticket"]["id"])

    response = post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/resolution-confirmation",
        json={"resolved": False},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["safe_status_code"] in {"in_progress", "open"}
    assert payload["feedback_state"] == "not_requested"
    ticket = client.get(f"/tickets/{bundle['ticket']['id']}").json()
    assert ticket["status"] == "in_progress"
    assert ticket["feedback_state"] == "not_requested"


def test_feedback_submission_stores_csat_and_closes_ticket(
    client: TestClient,
) -> None:
    bundle = create_customer_ticket(client)
    resolve_ticket(client, bundle["ticket"]["id"])
    post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/resolution-confirmation",
        json={"resolved": True},
    )

    response = post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/feedback",
        json={"rating": 4, "comment": "Helpful and clear."},
    )

    assert response.status_code == 201
    feedback = response.json()
    assert feedback["ticket_id"] == bundle["ticket"]["id"]
    assert feedback["rating"] == 4
    assert feedback["comment"] == "Helpful and clear."
    ticket = client.get(f"/tickets/{bundle['ticket']['id']}").json()
    assert ticket["status"] == "closed"
    assert ticket["feedback_state"] == "submitted"
    assert ticket["customer_feedback_rating"] == 4
    assert ticket["customer_feedback_comment"] == "Helpful and clear."


def test_duplicate_feedback_submission_is_idempotent(client: TestClient) -> None:
    bundle = create_customer_ticket(client)
    resolve_ticket(client, bundle["ticket"]["id"])
    post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/resolution-confirmation",
        json={"resolved": True},
    )
    body = {"rating": 5, "comment": "Great."}

    first = post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/feedback",
        json=body,
    )
    second = post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/feedback",
        json=body,
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]


def test_unrelated_customer_cannot_confirm_or_submit_feedback(
    client: TestClient,
) -> None:
    bundle = create_customer_ticket(client)
    resolve_ticket(client, bundle["ticket"]["id"])
    other = create_customer_ticket(client)
    other_token = other["customer_token"]

    confirm = post_as(
        client,
        other_token,
        f"/customer/tickets/{bundle['ticket']['id']}/resolution-confirmation",
        json={"resolved": True},
    )
    feedback = post_as(
        client,
        other_token,
        f"/customer/tickets/{bundle['ticket']['id']}/feedback",
        json={"rating": 1},
    )

    assert confirm.status_code == 404
    assert feedback.status_code == 404


def test_customer_api_does_not_expose_internal_feedback_metadata(
    client: TestClient,
) -> None:
    bundle = create_customer_ticket(client)
    resolve_ticket(client, bundle["ticket"]["id"])
    post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/resolution-confirmation",
        json={"resolved": True},
    )
    post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/feedback",
        json={"rating": 5, "comment": "Private customer comment."},
    )

    detail = get_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}",
    ).json()

    assert detail["has_feedback"] is True
    assert "customer_feedback_rating" not in detail
    assert "customer_feedback_comment" not in detail


def test_feedback_decline_closes_without_csat(client: TestClient) -> None:
    bundle = create_customer_ticket(client)
    resolve_ticket(client, bundle["ticket"]["id"])
    post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/resolution-confirmation",
        json={"resolved": True},
    )

    response = post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/feedback/decline",
        json={},
    )

    assert response.status_code == 200
    ticket = client.get(f"/tickets/{bundle['ticket']['id']}").json()
    assert ticket["status"] == "closed"
    assert ticket["feedback_state"] == "declined"
    assert ticket["customer_feedback_rating"] is None


def test_reopen_preserves_feedback_history_and_clears_stale_resolution(
    client: TestClient,
) -> None:
    bundle = create_customer_ticket(client)
    resolve_ticket(client, bundle["ticket"]["id"])
    post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/resolution-confirmation",
        json={"resolved": True},
    )
    post_as(
        client,
        bundle["customer_token"],
        f"/customer/tickets/{bundle['ticket']['id']}/feedback",
        json={"rating": 3, "comment": "It worked eventually."},
    )

    reopen = client.post(
        f"/tickets/{bundle['ticket']['id']}/reopen",
        json={"reason": "Customer has a related follow-up."},
    )

    assert reopen.status_code == 200
    ticket = client.get(f"/tickets/{bundle['ticket']['id']}").json()
    assert ticket["status"] == "open"
    assert ticket["feedback_state"] == "submitted"
    assert ticket["customer_feedback_rating"] == 3
    assert ticket["resolution_code"] is None
    assert ticket["resolution_summary"] is None
