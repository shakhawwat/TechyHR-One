from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.approval_request import (
    ApprovalRequest,
    ApprovalStatus,
)
from tests.integration.return_replacement_helpers import (
    historical_delivery_timestamp,
    seed_return_replacement_policy,
)


PASSWORD = "StrongPassword123!"


def create_user(
    client: TestClient,
    *,
    role: str,
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"approval-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": "Approval Test User",
            "role": role,
        },
    )

    assert response.status_code == 201
    return response.json()


def auth_headers(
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


def create_pending_approval(
    client: TestClient,
) -> dict[str, object]:
    customer_user = create_user(
        client,
        role="customer",
    )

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

    order_response = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "order_number": f"APPROVAL-{uuid4()}",
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Approval Test Product",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "75.00",
                }
            ],
        },
    )

    assert order_response.status_code == 201

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Please refund this order",
            "category": "refund",
            "priority": "normal",
        },
    )

    assert ticket_response.status_code == 201
    ticket = ticket_response.json()

    conversation_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket["id"],
            "channel": "web_chat",
        },
    )

    assert conversation_response.status_code == 201
    conversation = conversation_response.json()

    customer_message_response = client.post(
        "/messages",
        headers=auth_headers(
            client,
            customer_user,
        ),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": "I want a refund for this order.",
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert customer_message_response.status_code == 201
    customer_message = customer_message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": customer_message["id"],
        },
    )

    assert process_response.status_code == 201

    agent_run = process_response.json()

    assert agent_run["status"] == "waiting_for_approval"
    assert len(agent_run["approval_requests"]) == 1

    return {
        "customer_user": customer_user,
        "customer": customer,
        "ticket": ticket,
        "conversation": conversation,
        "customer_message": customer_message,
        "agent_run": agent_run,
        "approval": agent_run["approval_requests"][0],
    }


def create_manual_approval_request(
    client: TestClient,
    agent_run_id: str,
) -> UUID:
    async def _create() -> UUID:
        async with AsyncSessionLocal() as session:
            approval = ApprovalRequest(
                agent_run_id=UUID(agent_run_id),
                requested_by_id=None,
                status=ApprovalStatus.PENDING,
                reason="Manual review required.",
                draft_content="Manual review draft.",
                approval_metadata={},
            )
            session.add(approval)
            await session.commit()
            await session.refresh(approval)
            return approval.id

    assert client.portal is not None
    return client.portal.call(_create)


def create_return_replacement_pending_approval(
    client: TestClient,
) -> dict[str, object]:
    customer_user = create_user(
        client,
        role="customer",
    )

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

    seed_return_replacement_policy(client)

    order_number = f"SO-Return-{uuid4().hex[:12]}"

    order_response = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "order_number": order_number,
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Return Review Hoodie",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 2,
                    "unit_price": "25.00",
                }
            ],
        },
    )

    assert order_response.status_code == 201
    order = order_response.json()

    order_update_response = client.patch(
        f"/orders/{order['id']}",
        json={
            "status": "confirmed",
            "payment_status": "paid",
            "fulfillment_status": "processing",
        },
    )

    assert order_update_response.status_code == 200
    order = order_update_response.json()

    delivered_response = client.patch(
        f"/orders/{order['id']}",
        json={
            "status": "delivered",
            "payment_status": "paid",
            "fulfillment_status": "fulfilled",
            "delivered_at": historical_delivery_timestamp(),
        },
    )

    assert delivered_response.status_code == 200
    delivered_response.json()

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Need a return or replacement",
            "category": "product",
            "priority": "normal",
        },
    )

    assert ticket_response.status_code == 201
    ticket = ticket_response.json()

    conversation_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket["id"],
            "channel": "web_chat",
        },
    )

    assert conversation_response.status_code == 201
    conversation = conversation_response.json()

    customer_message_response = client.post(
        "/messages",
        headers=auth_headers(
            client,
            customer_user,
        ),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": (
                "I received a damaged item in order "
                f"{order_number.lower()}."
            ),
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert customer_message_response.status_code == 201
    customer_message = customer_message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": customer_message["id"],
        },
    )

    assert process_response.status_code == 201
    agent_run = process_response.json()

    assert agent_run["status"] == "waiting_for_approval"
    assert len(agent_run["approval_requests"]) == 1

    return {
        "customer_user": customer_user,
        "customer": customer,
        "order": order,
        "ticket": ticket,
        "conversation": conversation,
        "customer_message": customer_message,
        "agent_run": agent_run,
        "approval": agent_run["approval_requests"][0],
    }


def create_cancellation_pending_approval(
    client: TestClient,
) -> dict[str, object]:
    customer_user = create_user(
        client,
        role="customer",
    )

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

    order_number = f"SO-Cancel-{uuid4().hex[:12]}"

    order_response = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "order_number": order_number,
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Cancellation Review Product",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "75.00",
                }
            ],
        },
    )

    assert order_response.status_code == 201
    order = order_response.json()

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Please cancel this order",
            "category": "cancellation",
            "priority": "normal",
        },
    )

    assert ticket_response.status_code == 201
    ticket = ticket_response.json()

    conversation_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket["id"],
            "channel": "web_chat",
        },
    )

    assert conversation_response.status_code == 201
    conversation = conversation_response.json()

    customer_message_response = client.post(
        "/messages",
        headers=auth_headers(
            client,
            customer_user,
        ),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": (
                "Please cancel order "
                f"{order['order_number'].lower()}."
            ),
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert customer_message_response.status_code == 201
    customer_message = customer_message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": customer_message["id"],
        },
    )

    assert process_response.status_code == 201
    agent_run = process_response.json()

    assert agent_run["status"] == "waiting_for_approval"
    assert len(agent_run["approval_requests"]) == 1

    return {
        "customer_user": customer_user,
        "customer": customer,
        "ticket": ticket,
        "conversation": conversation,
        "customer_message": customer_message,
        "agent_run": agent_run,
        "approval": agent_run["approval_requests"][0],
    }


def create_payment_issue_pending_approval(
    client: TestClient,
) -> dict[str, object]:
    customer_user = create_user(
        client,
        role="customer",
    )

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

    order_number = f"SO-Payment-{uuid4().hex[:12]}"

    order_response = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "order_number": order_number,
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Payment Review Product",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "75.00",
                }
            ],
        },
    )

    assert order_response.status_code == 201
    order = order_response.json()

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Duplicate charge on my card",
            "category": "payment",
            "priority": "normal",
        },
    )

    assert ticket_response.status_code == 201
    ticket = ticket_response.json()

    conversation_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket["id"],
            "channel": "web_chat",
        },
    )

    assert conversation_response.status_code == 201
    conversation = conversation_response.json()

    customer_message_response = client.post(
        "/messages",
        headers=auth_headers(
            client,
            customer_user,
        ),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": (
                "I was charged twice for order "
                f"{order_number.lower()}."
            ),
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert customer_message_response.status_code == 201
    customer_message = customer_message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": customer_message["id"],
        },
    )

    assert process_response.status_code == 201

    agent_run = process_response.json()

    assert agent_run["status"] == "waiting_for_approval"
    assert len(agent_run["approval_requests"]) == 1

    return {
        "customer_user": customer_user,
        "customer": customer,
        "order": order,
        "ticket": ticket,
        "conversation": conversation,
        "customer_message": customer_message,
        "agent_run": agent_run,
        "approval": agent_run["approval_requests"][0],
    }


def test_approve_updates_agent_run_but_does_not_create_message(
    client: TestClient,
) -> None:
    context = create_pending_approval(client)
    approval = context["approval"]

    response = client.post(
        f"/ai/approvals/{approval['id']}/approve",
        json={
            "reviewer_notes": (
                "Refund response reviewed and approved."
            ),
        },
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["approval"]["status"] == "approved"
    assert payload["approval"]["reviewed_by_id"] is not None
    assert payload["approval"]["reviewed_at"] is not None
    assert payload["agent_run"]["status"] == "completed"
    assert payload.get("message_id") is None

    steps = payload["agent_run"]["steps"]

    assert len(steps) == 12
    assert steps[-1]["step_name"] == "approval_completed"

    ticket_response = client.get(
        f"/tickets/{context['ticket']['id']}",
    )

    assert ticket_response.status_code == 200
    assert ticket_response.json()["status"] == "waiting_for_approval"


def test_reject_does_not_create_ai_message(
    client: TestClient,
) -> None:
    context = create_pending_approval(client)
    approval = context["approval"]

    messages_before = client.get(
        "/messages/conversation/"
        f"{context['conversation']['id']}",
    )

    assert messages_before.status_code == 200
    before_count = len(messages_before.json())

    response = client.post(
        f"/ai/approvals/{approval['id']}/reject",
        json={
            "reviewer_notes": (
                "Draft requires a manually written response."
            ),
        },
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["approval"]["status"] == "rejected"
    assert payload["agent_run"]["status"] == "cancelled"
    assert payload["message_id"] is None
    assert len(payload["agent_run"]["steps"]) == 12
    assert (
        payload["agent_run"]["steps"][-1]["step_name"]
        == "approval_rejected"
    )

    messages_after = client.get(
        "/messages/conversation/"
        f"{context['conversation']['id']}",
    )

    assert messages_after.status_code == 200
    assert len(messages_after.json()) == before_count

    ticket_response = client.get(
        f"/tickets/{context['ticket']['id']}",
    )

    assert ticket_response.status_code == 200
    assert ticket_response.json()["status"] == "in_progress"


def test_reviewed_approval_cannot_be_reviewed_again(
    client: TestClient,
) -> None:
    context = create_pending_approval(client)
    approval_id = context["approval"]["id"]

    first_response = client.post(
        f"/ai/approvals/{approval_id}/approve",
        json={
            "reviewer_notes": "Approved.",
        },
    )

    assert first_response.status_code == 200

    second_response = client.post(
        f"/ai/approvals/{approval_id}/reject",
        json={
            "reviewer_notes": "Attempted second review.",
        },
    )

    assert second_response.status_code == 422
    assert second_response.json() == {
        "detail": (
            "This approval request has already been reviewed."
        ),
    }


def test_customer_cannot_review_approval(
    client: TestClient,
) -> None:
    context = create_pending_approval(client)

    response = client.post(
        "/ai/approvals/"
        f"{context['approval']['id']}/approve",
        headers=auth_headers(
            client,
            context["customer_user"],
        ),
        json={
            "reviewer_notes": "Unauthorized approval.",
        },
    )

    assert response.status_code == 403


def test_missing_approval_returns_404(
    client: TestClient,
) -> None:
    response = client.post(
        f"/ai/approvals/{uuid4()}/approve",
        json={
            "reviewer_notes": "Missing approval.",
        },
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Approval request not found.",
    }


def test_customer_cannot_read_refund_review(
    client: TestClient,
) -> None:
    context = create_pending_approval(client)

    response = client.get(
        "/ai/approvals/"
        f"{context['approval']['id']}"
        "/refund-review",
        headers=auth_headers(
            client,
            context["customer_user"],
        ),
    )

    assert response.status_code == 403


def test_customer_cannot_read_cancellation_review(
    client: TestClient,
) -> None:
    context = create_cancellation_pending_approval(client)

    response = client.get(
        "/ai/approvals/"
        f"{context['approval']['id']}"
        "/cancellation-review",
        headers=auth_headers(
            client,
            context["customer_user"],
        ),
    )

    assert response.status_code == 403


def test_staff_can_read_cancellation_review(
    client: TestClient,
) -> None:
    context = create_cancellation_pending_approval(client)
    approval = context["approval"]

    response = client.get(
        "/ai/approvals/"
        f"{approval['id']}"
        "/cancellation-review",
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["action_type"] == "cancellation_recommendation"
    assert payload["order_reference"] == (
        context["agent_run"]["approval_requests"][0][
            "approval_metadata"
        ]["order_reference"]
    )
    assert payload["requested_reference"] == (
        context["agent_run"]["approval_requests"][0][
            "approval_metadata"
        ]["requested_reference"]
    )
    assert payload["order_ownership_verified"] is True
    assert payload["cancellation_eligibility"]["decision"] == (
        "eligible"
    )


def test_customer_cannot_read_return_replacement_review(
    client: TestClient,
) -> None:
    context = create_return_replacement_pending_approval(client)

    response = client.get(
        "/ai/approvals/"
        f"{context['approval']['id']}"
        "/return-replacement-review",
        headers=auth_headers(
            client,
            context["customer_user"],
        ),
    )

    assert response.status_code == 403


def test_staff_can_read_return_replacement_review(
    client: TestClient,
) -> None:
    context = create_return_replacement_pending_approval(client)
    approval = context["approval"]

    response = client.get(
        "/ai/approvals/"
        f"{approval['id']}"
        "/return-replacement-review",
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["action_type"] == (
        "return_replacement_recommendation"
    )
    assert payload["order_reference"] == (
        context["agent_run"]["approval_requests"][0][
            "approval_metadata"
        ]["order_reference"]
    )
    assert payload["requested_reference"] == (
        context["agent_run"]["approval_requests"][0][
            "approval_metadata"
        ]["requested_reference"]
    )
    assert payload["order_ownership_verified"] is True
    assert payload["return_replacement_eligibility"][
        "decision"
    ] == "eligible", payload[
        "return_replacement_eligibility"
    ]
    assert payload["evidence_snapshot"]["issue_type"] == "damaged"


def test_customer_cannot_read_payment_issue_review(
    client: TestClient,
) -> None:
    context = create_payment_issue_pending_approval(client)

    response = client.get(
        "/ai/approvals/"
        f"{context['approval']['id']}"
        "/payment-issue-review",
        headers=auth_headers(
            client,
            context["customer_user"],
        ),
    )

    assert response.status_code == 403


def test_staff_can_read_payment_issue_review(
    client: TestClient,
) -> None:
    context = create_payment_issue_pending_approval(client)
    approval = context["approval"]

    response = client.get(
        "/ai/approvals/"
        f"{approval['id']}"
        "/payment-issue-review",
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["action_type"] == (
        "payment_issue_recommendation"
    )
    assert payload["order_reference"] == (
        context["agent_run"]["approval_requests"][0][
            "approval_metadata"
        ]["order_reference"]
    )
    assert payload["requested_reference"] == (
        context["agent_run"]["approval_requests"][0][
            "approval_metadata"
        ]["requested_reference"]
    )
    assert payload["order_ownership_verified"] is True
    assert payload["payment_issue_analysis"]["decision"] == (
        "eligible_for_review"
    )
    assert payload["payment_issue_analysis"]["issue_type"] == (
        "duplicate_charge"
    )


def test_staff_can_read_escalation_review(
    client: TestClient,
) -> None:
    context = create_return_replacement_pending_approval(client)
    approval = context["approval"]

    response = client.get(
        "/ai/approvals/"
        f"{approval['id']}"
        "/escalation-review",
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["action_type"] == (
        "return_replacement_recommendation"
    )
    assert payload["handoff_type"] in {
        "standard_handoff",
        "priority_handoff",
    }
    assert payload["queue"] == "returns_team"
    assert payload["requires_human"] is True
    assert payload["approval_status"] == "pending"
    assert payload["escalation_routing"]["handoff_type"] == (
        payload["handoff_type"]
    )
    assert payload["escalation_routing"]["queue"] == "returns_team"
    assert payload["escalation_routing"]["breached"] in {
        True,
        False,
    }


def test_customer_cannot_read_escalation_review(
    client: TestClient,
) -> None:
    context = create_return_replacement_pending_approval(client)

    response = client.get(
        "/ai/approvals/"
        f"{context['approval']['id']}"
        "/escalation-review",
        headers=auth_headers(
            client,
            context["customer_user"],
        ),
    )

    assert response.status_code == 403


def test_non_escalation_approval_rejected_by_escalation_review(
    client: TestClient,
) -> None:
    context = create_pending_approval(client)
    manual_approval_id = create_manual_approval_request(
        client,
        context["agent_run"]["id"],
    )

    response = client.get(
        "/ai/approvals/"
        f"{manual_approval_id}"
        "/escalation-review",
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": (
            "This approval request does not include escalation "
            "routing metadata."
        ),
    }


def test_missing_escalation_approval_returns_404(
    client: TestClient,
) -> None:
    response = client.get(
        f"/ai/approvals/{uuid4()}/escalation-review",
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Approval request not found.",
    }
