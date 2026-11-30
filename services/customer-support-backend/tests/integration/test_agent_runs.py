from uuid import uuid4

from fastapi.testclient import TestClient

from tests.integration.return_replacement_helpers import (
    historical_delivery_timestamp,
    seed_return_replacement_policy,
)


PASSWORD = "StrongPassword123!"


def seed_refund_policy(client: TestClient) -> dict[str, object]:
    unique_id = uuid4().hex[:8]
    create_response = client.post(
        "/knowledge/documents",
        json={
            "title": f"Refund Eligibility Policy {unique_id}",
            "slug": f"refund-eligibility-policy-{unique_id}",
            "description": "Machine-readable refund eligibility guidance.",
            "document_type": "refund",
            "source_name": "Support Operations",
            "mime_type": "text/plain",
                "original_content": (
                    "Refund eligibility policy: customers may request a refund "
                    "within 30 days of order placement for verified paid orders. "
                    "Approved refund payments are returned to the original "
                    "payment method. "
                    f"Policy test reference: {unique_id}."
                ),
            "language": "en",
            "tags": [
                "refund",
                "eligibility",
            ],
            "document_metadata": {
                "department": "support",
            },
        },
    )
    assert create_response.status_code == 201
    document = create_response.json()

    ingest_response = client.post(
        f"/knowledge/documents/{document['id']}/ingest",
    )
    assert ingest_response.status_code == 200

    activate_response = client.post(
        f"/knowledge/documents/{document['id']}/activate",
    )
    assert activate_response.status_code == 200
    return activate_response.json()


def create_customer_user(
    client: TestClient,
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"agent-customer-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": "Agent Workflow Customer",
            "role": "customer",
        },
    )

    assert response.status_code == 201
    return response.json()


def customer_headers(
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


def create_agent_context(
    client: TestClient,
) -> dict[str, dict[str, object]]:
    user = create_customer_user(client)

    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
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
            "subject": "My order has not arrived",
            "category": "shipping",
            "priority": "high",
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

    message_response = client.post(
        "/messages",
        headers=customer_headers(client, user),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": "My package is five days late.",
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert message_response.status_code == 201

    return {
        "user": user,
        "customer": customer,
        "ticket": ticket,
        "conversation": conversation,
        "message": message_response.json(),
    }


def test_create_and_retrieve_agent_run(
    client: TestClient,
) -> None:
    context = create_agent_context(client)

    response = client.post(
        f"/ai/tickets/{context['ticket']['id']}/process",
        json={
            "conversation_id": context["conversation"]["id"],
            "triggering_message_id": context["message"]["id"],
            "workflow_name": "support_ticket_workflow",
            "workflow_version": "1.0.0",
        },
    )

    assert response.status_code == 201

    agent_run = response.json()

    assert agent_run["ticket_id"] == context["ticket"]["id"]
    assert (
        agent_run["conversation_id"]
        == context["conversation"]["id"]
    )
    assert agent_run["status"] == "completed", {
        "status": agent_run.get("status"),
        "intent": agent_run.get("intent"),
        "risk_level": agent_run.get("risk_level"),
        "requires_approval": agent_run.get("requires_approval"),
        "approval_reason": agent_run.get("approval_reason"),
        "state_json": {
            key: agent_run.get("state_json", {}).get(key)
            for key in (
                "escalation_handoff_type",
                "escalation_queue",
                "escalation_priority",
                "escalation_reason_codes",
                "escalation_explanation",
                "requires_human_handoff",
                "requires_supervisor",
                "sla_minutes",
                "payment_issue_analysis",
                "refund_eligibility",
                "cancellation_eligibility",
                "return_replacement_eligibility",
            )
        },
    }
    assert agent_run["workflow_name"] == (
        "support_ticket_workflow"
    )
    assert len(agent_run["steps"]) == 11
    assert agent_run["steps"][0]["step_name"] == "initialize_run"
    assert agent_run["steps"][0]["status"] == "completed"

    get_response = client.get(
        f"/ai/runs/{agent_run['id']}",
    )

    assert get_response.status_code == 200
    assert get_response.json()["id"] == agent_run["id"]

    steps_response = client.get(
        f"/ai/runs/{agent_run['id']}/steps",
    )

    assert steps_response.status_code == 200
    assert len(steps_response.json()) == 11


def test_rejects_conversation_from_another_ticket(
    client: TestClient,
) -> None:
    first = create_agent_context(client)
    second = create_agent_context(client)

    response = client.post(
        f"/ai/tickets/{first['ticket']['id']}/process",
        json={
            "conversation_id": second["conversation"]["id"],
            "triggering_message_id": second["message"]["id"],
        },
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": (
            "Conversation does not belong to the specified ticket."
        ),
    }


def test_rejects_message_from_another_conversation(
    client: TestClient,
) -> None:
    first = create_agent_context(client)
    second = create_agent_context(client)

    response = client.post(
        f"/ai/tickets/{first['ticket']['id']}/process",
        json={
            "conversation_id": first["conversation"]["id"],
            "triggering_message_id": second["message"]["id"],
        },
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": (
            "Triggering message does not belong to the "
            "specified conversation."
        ),
    }


def test_customer_cannot_start_agent_run(
    client: TestClient,
) -> None:
    context = create_agent_context(client)

    response = client.post(
        f"/ai/tickets/{context['ticket']['id']}/process",
        headers=customer_headers(
            client,
            context["user"],
        ),
        json={
            "conversation_id": context["conversation"]["id"],
            "triggering_message_id": context["message"]["id"],
        },
    )

    assert response.status_code == 403


def test_missing_agent_run_returns_404(
    client: TestClient,
) -> None:
    response = client.get(
        f"/ai/runs/{uuid4()}",
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Agent run not found.",
    }


def test_refund_workflow_requires_approval(
    client: TestClient,
) -> None:
    seed_refund_policy(client)
    user = create_customer_user(client)

    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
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
            "order_number": f"SO-REFUND-{uuid4()}",
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Refund Test Item",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "50.00",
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

    order_before = {
        "status": order["status"],
        "payment_status": order["payment_status"],
        "fulfillment_status": order["fulfillment_status"],
    }

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "I need a refund",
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

    message_response = client.post(
        "/messages",
        headers=customer_headers(client, user),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": (
                "Please refund order "
                f"{order['order_number']}."
            ),
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert message_response.status_code == 201
    message = message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": message["id"],
        },
    )

    assert process_response.status_code == 201

    agent_run = process_response.json()

    assert agent_run["status"] == "waiting_for_approval", agent_run
    assert agent_run["intent"] == "refund_request"
    assert agent_run["risk_level"] == "high"
    assert agent_run["requires_approval"] is True
    assert agent_run["draft_response"] is not None
    assert len(agent_run["steps"]) == 11
    assert len(agent_run["approval_requests"]) == 1

    approval = agent_run["approval_requests"][0]

    assert approval["status"] == "pending"
    assert approval["draft_content"] == (
        agent_run["draft_response"]
    )
    assert approval["approval_metadata"]["escalation_handoff_type"] == (
        "standard_handoff"
    )
    assert approval["approval_metadata"]["escalation_queue"] == (
        "refund_review"
    )
    assert approval["approval_metadata"]["escalation_priority"] == (
        "normal"
    )
    assert approval["approval_metadata"][
        "requires_human_handoff"
    ] is True
    assert approval["approval_metadata"]["requires_supervisor"] is False
    assert approval["approval_metadata"]["sla_minutes"] == 240

    approval_response = client.get(
        f"/ai/approvals/{approval['id']}",
    )

    assert approval_response.status_code == 200
    assert approval_response.json()["id"] == approval["id"]

    refund_review_response = client.get(
        "/ai/approvals/"
        f"{approval['id']}/refund-review"
    )

    assert refund_review_response.status_code == 200

    refund_review = refund_review_response.json()

    assert refund_review["action_type"] == (
        "refund_recommendation"
    )
    assert refund_review[
        "order_ownership_verified"
    ] is True
    assert refund_review["order_reference"] == (
        order["order_number"]
    )

    eligibility = refund_review[
        "refund_eligibility"
    ]

    assert eligibility is not None
    assert eligibility["requires_approval"] is True
    assert eligibility["order_verified"] is True
    assert eligibility["decision"] == "eligible", eligibility
    assert eligibility["recommended_amount"] == "50.00"
    assert eligibility["currency"] == "USD"
    assert eligibility["policy_verified"] is True
    assert "verified_paid_order" in eligibility["reason_codes"]
    assert "within_refund_window" in eligibility["reason_codes"]

    approval_metadata = approval["approval_metadata"]

    assert approval_metadata["requested_reference"] == (
        order["order_number"].upper()
    )
    assert approval_metadata["order_reference"] == (
        order["order_number"]
    )
    assert approval_metadata["order_reference_type"] == (
        "order_number"
    )

    state_json = agent_run["state_json"]

    assert state_json["order_lookup_reference_value"] == (
        order["order_number"].upper()
    )
    assert state_json["order_lookup_ownership_verified"] is True
    assert state_json["escalation_handoff_type"] == (
        "standard_handoff"
    )
    assert state_json["escalation_queue"] == "refund_review"
    assert state_json["sla_minutes"] == 240

    order_after_response = client.get(
        f"/orders/{order['id']}",
    )

    assert order_after_response.status_code == 200

    order_after = order_after_response.json()

    assert order_after["status"] == order_before["status"]
    assert (
        order_after["payment_status"]
        == order_before["payment_status"]
    )
    assert (
        order_after["fulfillment_status"]
        == order_before["fulfillment_status"]
    )

    ticket_response = client.get(
        f"/tickets/{ticket['id']}",
    )

    assert ticket_response.status_code == 200
    assert ticket_response.json()["status"] == (
        "waiting_for_approval"
    )


def test_cancellation_workflow_requires_approval(
    client: TestClient,
) -> None:
    user = create_customer_user(client)

    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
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
                    "product_name": "Cancellation Test Item",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "50.00",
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
            "subject": "I need to cancel my order",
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

    message_response = client.post(
        "/messages",
        headers=customer_headers(client, user),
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

    assert message_response.status_code == 201
    message = message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": message["id"],
        },
    )

    assert process_response.status_code == 201

    agent_run = process_response.json()

    assert agent_run["status"] == "waiting_for_approval"
    assert agent_run["intent"] == "cancellation_request"
    assert agent_run["requires_approval"] is True
    assert len(agent_run["approval_requests"]) == 1

    approval = agent_run["approval_requests"][0]

    assert approval["status"] == "pending"
    assert approval["approval_metadata"]["action_type"] == (
        "cancellation_recommendation"
    )
    assert approval["approval_metadata"]["escalation_handoff_type"] == (
        "standard_handoff"
    )
    assert approval["approval_metadata"]["escalation_queue"] == (
        "general_support"
    )
    assert approval["approval_metadata"]["sla_minutes"] == 240
    assert approval["approval_metadata"]["order_reference"] == (
        order["order_number"]
    )
    assert approval["approval_metadata"]["requested_reference"] == (
        order["order_number"].upper()
    )
    assert approval["approval_metadata"]["order_reference_type"] == (
        "order_number"
    )

    cancellation_eligibility = approval["approval_metadata"][
        "cancellation_eligibility"
    ]

    assert cancellation_eligibility is not None
    assert cancellation_eligibility["decision"] == "eligible"
    assert "payment_not_captured" in (
        cancellation_eligibility["reason_codes"]
    )
    assert cancellation_eligibility[
        "cancellation_requires_refund"
    ] is False

    evidence_snapshot = approval["approval_metadata"][
        "evidence_snapshot"
    ]

    expected_cancellation_evidence = {
        "order_status": "pending",
        "payment_status": "pending",
        "fulfillment_status": "unfulfilled",
        "shipped_at": None,
        "delivered_at": None,
        "has_carrier_scan": False,
    }

    for key, expected_value in (
        expected_cancellation_evidence.items()
    ):
        assert evidence_snapshot[key] == expected_value

    approval_response = client.get(
        f"/ai/approvals/{approval['id']}",
    )

    assert approval_response.status_code == 200

    cancellation_review_response = client.get(
        "/ai/approvals/"
        f"{approval['id']}/cancellation-review"
    )

    assert cancellation_review_response.status_code == 200

    cancellation_review = cancellation_review_response.json()

    assert cancellation_review["action_type"] == (
        "cancellation_recommendation"
    )
    assert cancellation_review["order_reference"] == (
        order["order_number"]
    )
    assert cancellation_review["requested_reference"] == (
        order["order_number"].upper()
    )
    assert cancellation_review["order_reference_type"] == (
        "order_number"
    )
    assert cancellation_review["order_ownership_verified"] is True
    assert cancellation_review["cancellation_eligibility"][
        "decision"
    ] == "eligible"
    assert cancellation_review["evidence_snapshot"] == {
        "order_status": "pending",
        "payment_status": "pending",
        "fulfillment_status": "unfulfilled",
        "shipped_at": None,
        "delivered_at": None,
        "has_carrier_scan": False,
    }

    approval_result = client.post(
        f"/ai/approvals/{approval['id']}/approve",
        json={
            "reviewer_notes": (
                "Cancellation recommendation reviewed and approved."
            ),
        },
    )

    assert approval_result.status_code == 200

    approved_payload = approval_result.json()

    assert approved_payload["approval"]["status"] == "approved"
    assert approved_payload["agent_run"]["status"] == "completed"

    order_after_response = client.get(
        f"/orders/{order['id']}",
    )

    assert order_after_response.status_code == 200

    order_after = order_after_response.json()

    assert order_after["status"] == "pending"
    assert order_after["fulfillment_status"] == "unfulfilled"
    assert order_after["payment_status"] == "pending"
    assert order_after["cancelled_at"] is None


def test_return_replacement_workflow_requires_approval(
    client: TestClient,
) -> None:
    user = create_customer_user(client)

    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
    )

    assert customer_response.status_code == 201
    customer = customer_response.json()

    order_number = f"SO-Return-{uuid4().hex[:12]}"

    seed_return_replacement_policy(client)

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
                    "product_name": "Return Workflow Hoodie",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 2,
                    "unit_price": "25.00",
                }
            ],
        },
    )

    assert order_response.status_code == 201
    order = order_response.json()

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
    order = delivered_response.json()
    order_before = {
        "status": order["status"],
        "payment_status": order["payment_status"],
        "fulfillment_status": order["fulfillment_status"],
        "cancelled_at": order["cancelled_at"],
    }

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

    message_response = client.post(
        "/messages",
        headers=customer_headers(client, user),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": (
                "I received a damaged item in order "
                f"{order['order_number'].lower()}."
            ),
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert message_response.status_code == 201
    message = message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": message["id"],
        },
    )

    assert process_response.status_code == 201

    agent_run = process_response.json()

    assert agent_run["status"] == "waiting_for_approval"
    assert agent_run["intent"] == "return_replacement_request"
    assert agent_run["requires_approval"] is True
    assert len(agent_run["approval_requests"]) == 1

    approval = agent_run["approval_requests"][0]

    assert approval["approval_metadata"]["action_type"] == (
        "return_replacement_recommendation"
    )
    assert approval["approval_metadata"]["order_reference"] == (
        order["order_number"]
    )
    assert approval["approval_metadata"]["requested_reference"] == (
        order["order_number"].upper()
    )
    assert approval["approval_metadata"]["order_reference_type"] == (
        "order_number"
    )

    return_replacement_eligibility = approval["approval_metadata"][
        "return_replacement_eligibility"
    ]

    assert return_replacement_eligibility is not None
    assert (
        return_replacement_eligibility["decision"]
        == "eligible"
    ), return_replacement_eligibility
    assert return_replacement_eligibility[
        "recommended_resolution"
    ] == "return_or_replacement"
    assert return_replacement_eligibility["issue_type"] == "damaged"
    assert return_replacement_eligibility[
        "refund_may_be_required"
    ] is True

    evidence_snapshot = approval["approval_metadata"][
        "evidence_snapshot"
    ]

    assert evidence_snapshot["order_status"] == "delivered"
    assert evidence_snapshot["payment_status"] == "paid"
    assert evidence_snapshot["fulfillment_status"] == "fulfilled"
    assert evidence_snapshot["issue_type"] == "damaged"
    assert evidence_snapshot["affected_items"]

    state_json = agent_run["state_json"]

    assert state_json["triggering_message"] == (
        "I received a damaged item in order "
        f"{order['order_number'].lower()}."
    )
    assert state_json["return_replacement_eligibility"][
        "decision"
    ] == "eligible"
    assert state_json["return_replacement_decision"] == "eligible"
    assert state_json["escalation_handoff_type"] == (
        "standard_handoff"
    )
    assert state_json["escalation_queue"] == "returns_team"
    assert state_json["sla_minutes"] == 240

    order_after_response = client.get(
        f"/orders/{order['id']}",
    )

    assert order_after_response.status_code == 200
    order_after = order_after_response.json()

    assert order_after["status"] == order_before["status"]
    assert (
        order_after["payment_status"]
        == order_before["payment_status"]
    )
    assert (
        order_after["fulfillment_status"]
        == order_before["fulfillment_status"]
    )
    assert order_after["cancelled_at"] == order_before["cancelled_at"]


def test_return_replacement_manual_review_routes_to_supervisor(
    client: TestClient,
) -> None:
    user = create_customer_user(client)

    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
    )

    assert customer_response.status_code == 201
    customer = customer_response.json()

    order_number = f"SO-Return-Manual-{uuid4().hex[:12]}"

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
    order = delivered_response.json()
    order_before = {
        "status": order["status"],
        "payment_status": order["payment_status"],
        "fulfillment_status": order["fulfillment_status"],
        "cancelled_at": order["cancelled_at"],
    }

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

    message_response = client.post(
        "/messages",
        headers=customer_headers(client, user),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": (
                "I received a damaged item and need a "
                "return or replacement, but I do not "
                "have the order number."
            ),
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert message_response.status_code == 201
    message = message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": message["id"],
        },
    )

    assert process_response.status_code == 201

    agent_run = process_response.json()

    assert agent_run["status"] == "waiting_for_approval"
    assert agent_run["intent"] == "return_replacement_request"
    assert agent_run["requires_approval"] is True
    assert len(agent_run["approval_requests"]) == 1

    approval = agent_run["approval_requests"][0]

    eligibility = approval["approval_metadata"][
        "return_replacement_eligibility"
    ]

    assert eligibility["decision"] == "manual_review", eligibility
    assert "missing_verified_order" in eligibility["reason_codes"]

    assert approval["approval_metadata"]["action_type"] == (
        "return_replacement_recommendation"
    )
    assert approval["approval_metadata"]["escalation_handoff_type"] == (
        "supervisor_handoff"
    )
    assert approval["approval_metadata"]["escalation_queue"] == (
        "supervisor_review"
    )
    assert approval["approval_metadata"]["requires_supervisor"] is True
    assert approval["approval_metadata"]["sla_minutes"] == 60

    review_response = client.get(
        f"/ai/approvals/{approval['id']}/escalation-review",
    )

    assert review_response.status_code == 200
    review = review_response.json()

    assert review["handoff_type"] == "supervisor_handoff"
    assert review["queue"] == "supervisor_review"
    assert review["requires_supervisor"] is True
    assert review["sla_minutes"] == 60

    order_after_response = client.get(
        f"/orders/{order['id']}",
    )

    assert order_after_response.status_code == 200
    order_after = order_after_response.json()

    assert order_after["status"] == order_before["status"]
    assert (
        order_after["payment_status"]
        == order_before["payment_status"]
    )
    assert (
        order_after["fulfillment_status"]
        == order_before["fulfillment_status"]
    )
    assert order_after["cancelled_at"] == order_before["cancelled_at"]


def test_payment_issue_workflow_requires_approval(
    client: TestClient,
) -> None:
    user = create_customer_user(client)

    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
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
                    "product_name": "Payment Issue Headphones",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "49.99",
                }
            ],
        },
    )

    assert order_response.status_code == 201
    order = order_response.json()

    order_before = {
        "status": order["status"],
        "payment_status": order["payment_status"],
        "fulfillment_status": order["fulfillment_status"],
    }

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

    message_response = client.post(
        "/messages",
        headers=customer_headers(client, user),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": (
                "I was charged twice for order "
                f"{order['order_number'].lower()}."
            ),
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert message_response.status_code == 201
    message = message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": message["id"],
        },
    )

    assert process_response.status_code == 201

    agent_run = process_response.json()

    assert agent_run["status"] == "waiting_for_approval"
    assert agent_run["intent"] == "payment_issue"
    assert agent_run["risk_level"] == "high"
    assert agent_run["requires_approval"] is True
    assert len(agent_run["approval_requests"]) == 1

    approval = agent_run["approval_requests"][0]

    assert approval["status"] == "pending"
    assert approval["approval_metadata"]["action_type"] == (
        "payment_issue_recommendation"
    )
    assert approval["approval_metadata"]["payment_issue_type"] == (
        "duplicate_charge"
    )
    assert approval["approval_metadata"][
        "payment_provider_review_required"
    ] is True
    assert approval["approval_metadata"][
        "payment_issue_analysis"
    ]["decision"] == "eligible_for_review"
    assert approval["approval_metadata"]["escalation_handoff_type"] == (
        "priority_handoff"
    )
    assert approval["approval_metadata"]["escalation_queue"] == (
        "payment_risk"
    )
    assert approval["approval_metadata"][
        "escalation_priority"
    ] == "high"
    assert approval["approval_metadata"][
        "requires_human_handoff"
    ] is True
    assert approval["approval_metadata"][
        "requires_supervisor"
    ] is False
    assert approval["approval_metadata"]["sla_minutes"] == 120
    assert approval["approval_metadata"]["sla_due_at"] is not None

    state_json = agent_run["state_json"]

    assert state_json["payment_issue_type"] == "duplicate_charge"
    assert state_json["payment_issue_decision"] == (
        "eligible_for_review"
    )
    assert state_json["payment_provider_review_required"] is True
    assert state_json["escalation_handoff_type"] == (
        "priority_handoff"
    )
    assert state_json["escalation_queue"] == "payment_risk"
    assert state_json["escalation_priority"] == "high"
    assert state_json["requires_human_handoff"] is True
    assert state_json["requires_supervisor"] is False
    assert state_json["sla_minutes"] == 120

    review_response = client.get(
        f"/ai/approvals/{approval['id']}/payment-issue-review",
    )

    assert review_response.status_code == 200
    review = review_response.json()

    assert review["action_type"] == "payment_issue_recommendation"
    assert review["payment_issue_analysis"]["issue_type"] == (
        "duplicate_charge"
    )
    assert review["payment_issue_analysis"]["decision"] == (
        "eligible_for_review"
    )

    escalation_review_response = client.get(
        f"/ai/approvals/{approval['id']}/escalation-review",
    )

    assert escalation_review_response.status_code == 200
    escalation_review = escalation_review_response.json()

    assert escalation_review["handoff_type"] == (
        "priority_handoff"
    )
    assert escalation_review["queue"] == "payment_risk"
    assert escalation_review["priority"] == "high"
    assert escalation_review["requires_human"] is True
    assert escalation_review["requires_supervisor"] is False
    assert escalation_review["sla_minutes"] == 120
    assert escalation_review["approval_status"] == "pending"

    order_after_response = client.get(
        f"/orders/{order['id']}",
    )

    assert order_after_response.status_code == 200

    order_after = order_after_response.json()

    assert order_after["status"] == order_before["status"]
    assert (
        order_after["payment_status"]
        == order_before["payment_status"]
    )
    assert (
        order_after["fulfillment_status"]
        == order_before["fulfillment_status"]
    )


def test_unauthorized_charge_routes_to_urgent_fraud_review(
    client: TestClient,
) -> None:
    user = create_customer_user(client)

    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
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
            "order_number": f"SO-Fraud-{uuid4().hex[:12]}",
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Fraud Review Headphones",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "49.99",
                }
            ],
        },
    )

    assert order_response.status_code == 201
    order = order_response.json()

    order_before = {
        "status": order["status"],
        "payment_status": order["payment_status"],
        "fulfillment_status": order["fulfillment_status"],
    }

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Unauthorized charge on my card",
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

    message_response = client.post(
        "/messages",
        headers=customer_headers(client, user),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": (
                "I don't recognize the charge on order "
                f"{order['order_number'].lower()}."
            ),
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert message_response.status_code == 201
    message = message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": message["id"],
        },
    )

    assert process_response.status_code == 201

    agent_run = process_response.json()

    assert agent_run["status"] == "waiting_for_approval"
    assert agent_run["intent"] == "payment_issue"
    assert agent_run["state_json"]["payment_issue_type"] == (
        "unauthorized_charge"
    )
    assert agent_run["state_json"]["escalation_handoff_type"] == (
        "urgent_handoff"
    )
    assert agent_run["state_json"]["escalation_queue"] == (
        "fraud_review"
    )
    assert agent_run["state_json"]["escalation_priority"] == (
        "urgent"
    )
    assert agent_run["state_json"]["requires_supervisor"] is True
    assert agent_run["state_json"]["sla_minutes"] == 15
    assert agent_run["requires_approval"] is True
    assert len(agent_run["approval_requests"]) == 1

    approval = agent_run["approval_requests"][0]

    assert approval["approval_metadata"]["action_type"] == (
        "payment_issue_recommendation"
    )
    assert approval["approval_metadata"]["payment_issue_type"] == (
        "unauthorized_charge"
    )
    assert approval["approval_metadata"]["escalation_handoff_type"] == (
        "urgent_handoff"
    )
    assert approval["approval_metadata"]["escalation_queue"] == (
        "fraud_review"
    )
    assert approval["approval_metadata"]["escalation_priority"] == (
        "urgent"
    )
    assert approval["approval_metadata"]["requires_supervisor"] is True
    assert approval["approval_metadata"]["sla_minutes"] == 15

    review_response = client.get(
        f"/ai/approvals/{approval['id']}/escalation-review",
    )

    assert review_response.status_code == 200
    review = review_response.json()

    assert review["handoff_type"] == "urgent_handoff"
    assert review["queue"] == "fraud_review"
    assert review["priority"] == "urgent"
    assert review["requires_supervisor"] is True
    assert review["sla_minutes"] == 15
    assert review["approval_status"] == "pending"

    order_after_response = client.get(
        f"/orders/{order['id']}",
    )

    assert order_after_response.status_code == 200
    order_after = order_after_response.json()

    assert order_after["status"] == order_before["status"]
    assert order_after["payment_status"] == order_before["payment_status"]
    assert (
        order_after["fulfillment_status"]
        == order_before["fulfillment_status"]
    )


def test_payment_pending_information_only_completes_without_approval(
    client: TestClient,
) -> None:
    user = create_customer_user(client)

    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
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
            "order_number": f"SO-Pending-{uuid4().hex[:12]}",
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Pending Payment Headphones",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "49.99",
                }
            ],
        },
    )

    assert order_response.status_code == 201
    order = order_response.json()

    order_before = {
        "status": order["status"],
        "payment_status": order["payment_status"],
        "fulfillment_status": order["fulfillment_status"],
    }

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Payment pending for my order",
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

    message_response = client.post(
        "/messages",
        headers=customer_headers(client, user),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": (
                "My payment is still pending for order "
                f"{order['order_number'].lower()}."
            ),
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert message_response.status_code == 201
    message = message_response.json()

    process_response = client.post(
        f"/ai/tickets/{ticket['id']}/process",
        json={
            "conversation_id": conversation["id"],
            "triggering_message_id": message["id"],
        },
    )

    assert process_response.status_code == 201

    agent_run = process_response.json()

    assert agent_run["status"] == "completed"
    assert agent_run["requires_approval"] is False
    assert agent_run["state_json"]["requires_human_handoff"] is False
    assert agent_run["state_json"]["escalation_handoff_type"] == (
        "no_handoff"
    )
    assert agent_run["state_json"]["sla_minutes"] is None
    assert agent_run["approval_requests"] == []

    order_after_response = client.get(
        f"/orders/{order['id']}",
    )

    assert order_after_response.status_code == 200
    order_after = order_after_response.json()

    assert order_after["status"] == order_before["status"]
    assert order_after["payment_status"] == order_before["payment_status"]
    assert (
        order_after["fulfillment_status"]
        == order_before["fulfillment_status"]
    )


def test_urgent_shipping_ticket_requires_approval(
    client: TestClient,
) -> None:
    context = create_agent_context(client)

    update_response = client.patch(
        f"/tickets/{context['ticket']['id']}",
        json={
            "priority": "urgent",
        },
    )

    assert update_response.status_code == 200

    response = client.post(
        f"/ai/tickets/{context['ticket']['id']}/process",
        json={
            "conversation_id": context["conversation"]["id"],
            "triggering_message_id": context["message"]["id"],
        },
    )

    assert response.status_code == 201

    agent_run = response.json()

    assert agent_run["intent"] == "shipping_issue"
    assert agent_run["risk_level"] in {
        "high",
        "critical",
    }
    assert agent_run["requires_approval"] is True
    assert agent_run["status"] == "waiting_for_approval"


def test_agent_retrieves_active_knowledge_context(
    client: TestClient,
) -> None:
    unique_reference = uuid4().hex[:8]

    document_response = client.post(
        "/knowledge/documents",
        json={
            "title": "Shipping Delay Guidance",
            "slug": (
                f"shipping-delay-guidance-{unique_reference}"
            ),
            "description": (
                "Guidance for delayed customer deliveries."
            ),
            "document_type": "shipping",
            "source_name": "Support Operations",
            "mime_type": "text/plain",
            "original_content": (
                "Delayed Delivery Guidance:\n\n"
                "When a package is delayed, support should verify "
                "the tracking number and latest carrier scan before "
                "promising a replacement shipment.\n\n"
                f"Policy reference: {unique_reference}."
            ),
            "language": "en",
            "tags": [
                "shipping",
                "delivery",
                "tracking",
            ],
            "document_metadata": {
                "department": "support",
            },
        },
    )

    assert document_response.status_code == 201
    document = document_response.json()

    ingest_response = client.post(
        f"/knowledge/documents/{document['id']}/ingest",
    )

    assert ingest_response.status_code == 200

    activate_response = client.post(
        f"/knowledge/documents/{document['id']}/activate",
    )

    assert activate_response.status_code == 200

    context = create_agent_context(client)

    process_response = client.post(
        f"/ai/tickets/{context['ticket']['id']}/process",
        json={
            "conversation_id": context["conversation"]["id"],
            "triggering_message_id": context["message"]["id"],
        },
    )

    assert process_response.status_code == 201

    agent_run = process_response.json()

    assert len(agent_run["steps"]) == 11

    step_names = [
        step["step_name"]
        for step in agent_run["steps"]
    ]

    assert "retrieve_knowledge_context" in step_names

    knowledge_context = agent_run["state_json"][
        "knowledge_context"
    ]

    assert len(knowledge_context) >= 1
    assert len(knowledge_context) <= 3

    for item in knowledge_context:
        assert item["document_id"]
        assert item["document_title"]
        assert item["content"]
        assert item["score"] >= 0
        assert item["lexical_score"] >= 0
        assert item["vector_score"] >= 0
        assert item["embedding_model"] == (
            "deterministic-hash-v1"
        )

    expected_guidance = (
        "When a package is delayed, support should verify "
        "the tracking number and latest carrier scan before "
        "promising a replacement shipment."
    )
    matching_source = next(
        (
            item
            for item in knowledge_context
            if item["document_title"]
            == "Shipping Delay Guidance"
            and item["content"] == expected_guidance
        ),
        None,
    )

    assert matching_source is not None

    draft_response = agent_run["draft_response"]
    lowered_draft = draft_response.lower()

    assert (
        "available fulfillment and tracking details"
        in lowered_draft
    )
    assert "confirming the next step" in lowered_draft
    assert "Shipping Delay Guidance" not in draft_response
    assert "Support Operations" not in draft_response
    assert "Policy reference" not in draft_response
    assert unique_reference not in draft_response


def test_technical_intent_excludes_refund_documents(
    client: TestClient,
) -> None:
    unique_reference = uuid4().hex[:8]

    refund_response = client.post(
        "/knowledge/documents",
        json={
            "title": "Irrelevant Refund Guidance",
            "slug": f"irrelevant-refund-{unique_reference}",
            "description": "Refund-only guidance.",
            "document_type": "refund",
            "source_name": "Support Operations",
            "mime_type": "text/plain",
            "original_content": (
                "If a user cannot sign into their account, "
                "refunds are returned to the payment method. "
                f"Reference: {unique_reference}."
            ),
            "language": "en",
            "tags": [
                "refund",
                "login",
            ],
            "document_metadata": {
                "department": "support",
            },
        },
    )

    assert refund_response.status_code == 201
    refund_document = refund_response.json()

    assert client.post(
        f"/knowledge/documents/"
        f"{refund_document['id']}/ingest",
    ).status_code == 200

    assert client.post(
        f"/knowledge/documents/"
        f"{refund_document['id']}/activate",
    ).status_code == 200

    from app.services.knowledge_retrieval import (
        INTENT_DOCUMENT_TYPES,
    )

    assert "refund" not in (
        INTENT_DOCUMENT_TYPES["technical_issue"]
    )
