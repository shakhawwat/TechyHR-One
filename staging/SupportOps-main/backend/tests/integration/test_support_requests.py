import asyncio
from time import perf_counter
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.core.exceptions import BusinessRuleError
from app.models.agent_run import AgentRun
from app.models.agent_step import AgentStep
from app.models.approval_request import ApprovalRequest
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.customer_portal_claim import CustomerPortalClaim
from app.models.message import Message
from app.models.notification import Notification
from app.models.tenant import LEGACY_TENANT_ID
from app.models.ticket import Ticket
from app.models.ticket_assignment_event import TicketAssignmentEvent
from app.models.ticket_lifecycle_event import TicketLifecycleEvent
from app.services.assignment import AssignmentService
import app.services.support_request as support_request_service
from app.services.support_request import IDEMPOTENCY_KEY_FIELD


PASSWORD = "StrongPassword123!"


async def wait_until(
    predicate,
    *,
    timeout_seconds: float = 2.0,
    interval_seconds: float = 0.05,
) -> bool:
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    while asyncio.get_running_loop().time() < deadline:
        if await predicate():
            return True
        await asyncio.sleep(interval_seconds)
    return await predicate()


async def count_support_workflow_rows() -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        models = [
            ("conversations", Conversation),
            ("messages", Message),
            ("tickets", Ticket),
            ("ticket_lifecycle_events", TicketLifecycleEvent),
            ("agent_runs", AgentRun),
            ("agent_steps", AgentStep),
            ("approvals", ApprovalRequest),
            ("notifications", Notification),
        ]
        counts: dict[str, int] = {}
        for name, model in models:
            counts[name] = int(
                await session.scalar(select(func.count()).select_from(model))
                or 0
            )
        return counts


async def count_portal_claims_for_ticket(ticket_id: str) -> int:
    async with AsyncSessionLocal() as session:
        return int(
            await session.scalar(
                select(func.count())
                .select_from(CustomerPortalClaim)
                .where(CustomerPortalClaim.ticket_id == ticket_id)
            )
            or 0
        )


async def count_messages_for_ticket(ticket_id: str) -> int:
    async with AsyncSessionLocal() as session:
        return int(
            await session.scalar(
                select(func.count())
                .select_from(Message)
                .join(Conversation, Message.conversation_id == Conversation.id)
                .where(Conversation.ticket_id == ticket_id)
            )
            or 0
        )


async def count_assignment_failures_for_ticket(ticket_id: str) -> int:
    async with AsyncSessionLocal() as session:
        return int(
            await session.scalar(
                select(func.count())
                .select_from(TicketAssignmentEvent)
                .where(
                    TicketAssignmentEvent.ticket_id == ticket_id,
                    TicketAssignmentEvent.event_type == "automatic_assignment_failed",
                )
            )
            or 0
        )


async def count_staff_failure_messages_for_ticket(ticket_id: str) -> int:
    async with AsyncSessionLocal() as session:
        return int(
            await session.scalar(
                select(func.count())
                .select_from(Message)
                .join(Conversation, Message.conversation_id == Conversation.id)
                .where(
                    Conversation.ticket_id == ticket_id,
                    Message.message_metadata["operation"].as_string()
                    == "support_request_ai_enrichment",
                )
            )
            or 0
        )


async def count_messages_for_idempotency_key(request_key: str) -> int:
    async with AsyncSessionLocal() as session:
        return int(
            await session.scalar(
                select(func.count())
                .select_from(Message)
                .where(Message.message_metadata[IDEMPOTENCY_KEY_FIELD].as_string() == request_key)
            )
            or 0
        )


async def first_support_intake_state_for_ticket(ticket_id: str) -> dict[str, object]:
    async with AsyncSessionLocal() as session:
        message = (
            await session.execute(
                select(Message)
                .join(Conversation, Message.conversation_id == Conversation.id)
                .where(
                    Conversation.ticket_id == ticket_id,
                    Message.message_metadata["support_intake_state"].is_not(None),
                )
                .order_by(Message.created_at.asc())
            )
        ).scalars().first()
        assert message is not None
        state = message.message_metadata["support_intake_state"]
        assert isinstance(state, dict)
        return state


async def customer_metadata(customer_id: str) -> dict[str, object]:
    async with AsyncSessionLocal() as session:
        customer = await session.get(Customer, customer_id)
        assert customer is not None
        return customer.metadata_json


async def create_user(
    client: AsyncClient,
    *,
    role: str = "customer",
    email: str | None = None,
    full_name: str = "Support Request Test User",
) -> dict[str, object]:
    response = await client.post(
        "/users",
        json={
            "email": email or f"support-request-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": full_name,
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.json()


async def create_customer(
    client: AsyncClient,
    *,
    user_id: str,
) -> dict[str, object]:
    response = await client.post(
        "/customers",
        json={
            "user_id": user_id,
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
    )
    assert response.status_code == 201
    return response.json()


async def create_order(
    client: AsyncClient,
    *,
    customer_id: str,
    order_number: str,
) -> dict[str, object]:
    response = await client.post(
        "/orders",
        json={
            "customer_id": customer_id,
            "order_number": order_number,
            "tracking_number": f"TRK-{uuid4()}",
            "currency": "USD",
            "shipping_amount": "5.00",
            "tax_amount": "2.00",
            "items": [
                {
                    "product_id": str(uuid4()),
                    "product_name": "Demo Headphones",
                    "sku": "SKU-HEADPHONE-1",
                    "quantity": 1,
                    "unit_price": "20.00",
                }
            ],
        },
    )
    assert response.status_code == 201
    return response.json()


@pytest.mark.asyncio
async def test_support_request_creates_real_workflow(
    async_client: AsyncClient,
) -> None:
    customer_user = await create_user(
        async_client,
        email=f"customer-{uuid4()}@example.com",
        full_name="Amina Rahman",
    )
    customer = await create_customer(
        async_client,
        user_id=customer_user["id"],
    )
    order = await create_order(
        async_client,
        customer_id=customer["id"],
        order_number=f"ORD-{uuid4()}",
    )

    response = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"req-{uuid4()}"},
        json={
            "customer_email": customer_user["email"],
            "customer_name": "Amina Rahman",
            "order_number": order["order_number"],
            "subject": "Damaged headphones refund request",
            "category": "refund",
            "message": "My headphones arrived damaged and I want a refund.",
            "channel": "web",
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["customer_id"] == customer["id"]
    assert payload["order_id"] == order["id"]
    assert payload["ticket_number"].startswith("TKT-")
    assert payload["ticket_status"] in {
        "open",
        "triaged",
        "waiting_for_approval",
        "assigned",
        "in_progress",
        "resolved",
        "closed",
    }
    assert payload["agent_run_id"] is None
    assert payload["workflow_status"] == "queued"
    assert payload["portal_claim_token"]
    assert payload["portal_claim_expires_at"]
    assert payload["portal_url"].startswith("/support/claim?token=")
    assert payload["portal_claim_token"] in payload["portal_url"]


@pytest.mark.asyncio
async def test_support_request_portal_handoff_does_not_wait_for_post_intake_processing(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_post_intake_processing(**kwargs) -> None:  # noqa: ANN003
        started.set()
        await release.wait()

    monkeypatch.setattr(
        support_request_service,
        "run_support_request_post_intake_processing",
        slow_post_intake_processing,
    )

    request_started = perf_counter()
    response = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"req-{uuid4()}"},
        json={
            "customer_email": f"handoff-fast-{uuid4()}@example.com",
            "customer_name": "Fast Handoff Customer",
            "subject": "Headphones stopped working",
            "category": "technical",
            "message": "My headphones stopped working and I need help.",
            "channel": "web",
        },
    )
    elapsed = perf_counter() - request_started

    assert response.status_code == 201
    payload = response.json()
    assert payload["portal_claim_token"]
    assert payload["portal_url"].startswith("/support/claim?token=")
    assert payload["agent_run_id"] is None
    assert payload["workflow_status"] == "queued"
    async def post_intake_started() -> bool:
        return started.is_set()

    assert elapsed < 0.5
    assert await wait_until(post_intake_started)
    release.set()
    await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_support_request_can_start_without_order_number(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"req-{uuid4()}"},
        json={
            "customer_email": f"optional-order-{uuid4()}@example.com",
            "customer_name": "No Order Customer",
            "subject": "Headphones stopped working",
            "category": "technical",
            "message": "My headphones stopped working and I need help.",
            "channel": "web",
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["order_id"] is None
    assert payload["ticket_number"].startswith("TKT-")


@pytest.mark.asyncio
async def test_support_intake_verifies_valid_order_number(
    async_client: AsyncClient,
) -> None:
    customer_user = await create_user(
        async_client,
        email=f"customer-{uuid4()}@example.com",
        full_name="Amina Rahman",
    )
    customer = await create_customer(
        async_client,
        user_id=customer_user["id"],
    )
    order = await create_order(
        async_client,
        customer_id=customer["id"],
        order_number=f"ORD-{uuid4()}",
    )

    response = await async_client.post(
        "/support/intake/evaluate",
        json={
            "issue_description": "My headphones stopped working.",
            "order_number": order["order_number"],
            "email": customer_user["email"],
            "verification_attempts": 0,
            "asked_fields": ["order_number", "email"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["next_required_action"] == "CONFIRM_VERIFIED_ORDER"
    assert payload["order_verification_status"] == "order_verified"
    assert payload["verified_fields"]["order_id"] == order["id"]
    assert payload["order"]["order_number"] == order["order_number"]


@pytest.mark.asyncio
async def test_support_intake_invalid_order_uses_privacy_safe_message(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/support/intake/evaluate",
        json={
            "issue_description": "My headphones stopped working.",
            "order_number": f"ORD-{uuid4()}",
            "email": f"unknown-{uuid4()}@example.com",
            "verification_attempts": 1,
            "asked_fields": ["order_number", "email"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["order"] is None
    assert payload["order_verification_status"] == "order_not_found"
    assert "No account exists" not in payload["customer_safe_message"]
    assert "verified" not in payload["customer_safe_message"].lower()
    assert payload["internal_reason"] == "order_number_not_found"


@pytest.mark.asyncio
async def test_support_intake_invalid_order_without_email_requests_product_context(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/support/intake/evaluate",
        json={
            "issue_description": "I want a refund.",
            "order_number": f"ORD-{uuid4()}",
            "verification_attempts": 1,
            "asked_fields": ["order_number"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["order"] is None
    assert payload["order_verification_status"] == "order_not_found"
    assert payload["verified_fields"].get("order_number") is None
    assert payload["next_required_action"] == "REQUEST_EMAIL_AND_PRODUCT"
    assert "product_name" in payload["missing_fields"]
    assert "what item did you purchase" in payload["customer_safe_message"].lower()
    assert "what email address was used for that order" not in payload[
        "customer_safe_message"
    ].lower()


@pytest.mark.asyncio
async def test_support_intake_alternative_recovery_single_match(
    async_client: AsyncClient,
) -> None:
    customer_user = await create_user(
        async_client,
        email=f"customer-{uuid4()}@example.com",
        full_name="Amina Rahman",
    )
    customer = await create_customer(
        async_client,
        user_id=customer_user["id"],
    )
    order = await create_order(
        async_client,
        customer_id=customer["id"],
        order_number=f"ORD-{uuid4()}",
    )

    response = await async_client.post(
        "/support/intake/evaluate",
        json={
            "issue_description": "My headphones stopped working.",
            "order_id_unavailable": True,
            "email": customer_user["email"],
            "product_name": "Demo Headphones",
            "verification_attempts": 0,
            "asked_fields": ["order_number", "email", "product_name"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["next_required_action"] == "CONFIRM_VERIFIED_ORDER"
    assert payload["verified_fields"]["order_id"] == order["id"]
    assert "product_name" not in payload["missing_fields"]


@pytest.mark.asyncio
async def test_support_intake_alternative_recovery_multiple_matches_requests_date(
    async_client: AsyncClient,
) -> None:
    customer_user = await create_user(
        async_client,
        email=f"customer-{uuid4()}@example.com",
        full_name="Amina Rahman",
    )
    customer = await create_customer(
        async_client,
        user_id=customer_user["id"],
    )
    await create_order(
        async_client,
        customer_id=customer["id"],
        order_number=f"ORD-{uuid4()}",
    )
    await create_order(
        async_client,
        customer_id=customer["id"],
        order_number=f"ORD-{uuid4()}",
    )

    response = await async_client.post(
        "/support/intake/evaluate",
        json={
            "issue_description": "My headphones stopped working.",
            "order_id_unavailable": True,
            "email": customer_user["email"],
            "product_name": "Demo Headphones",
            "verification_attempts": 0,
            "asked_fields": ["order_number", "email", "product_name"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["next_required_action"] == "REQUEST_APPROXIMATE_PURCHASE_DATE"
    assert payload["order_verification_status"] == "multiple_order_candidates"
    assert payload["internal_reason"] == "multiple_order_candidates"
    assert "approximate_purchase_date" in payload["missing_fields"]
    assert "email" not in payload["missing_fields"]
    assert "product_name" not in payload["missing_fields"]


@pytest.mark.asyncio
async def test_support_intake_malformed_email_requests_correction(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/support/intake/evaluate",
        json={
            "issue_description": "My headphones stopped working.",
            "order_id_unavailable": True,
            "email": "broken-email",
            "product_name": "Demo Headphones",
            "verification_attempts": 0,
            "asked_fields": ["email"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["email_validation_status"] == "invalid_syntax"
    assert payload["next_required_action"] == "REQUEST_EMAIL_CORRECTION"
    assert "full email address" in payload["customer_safe_message"]


@pytest.mark.asyncio
async def test_support_intake_malformed_email_retries_then_handoff(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/support/intake/evaluate",
        json={
            "issue_description": "My headphones stopped working.",
            "order_id_unavailable": True,
            "email": "broken-email",
            "product_name": "Demo Headphones",
            "verification_attempts": 2,
            "asked_fields": ["email"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["email_validation_status"] == "invalid_syntax"
    assert payload["next_required_action"] == "HUMAN_HANDOFF"
    assert "saved your request" in payload["customer_safe_message"]


@pytest.mark.asyncio
async def test_malformed_email_handoff_persists_unverified_request(
    async_client: AsyncClient,
) -> None:
    evaluate = await async_client.post(
        "/support/intake/evaluate",
        json={
            "issue_description": "My headphones stopped working.",
            "order_id_unavailable": True,
            "email": "broken-email",
            "product_name": "Demo Headphones",
            "verification_attempts": 2,
            "asked_fields": ["email"],
        },
    )
    assert evaluate.status_code == 200
    assert evaluate.json()["next_required_action"] == "HUMAN_HANDOFF"

    submit = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"handoff-{uuid4()}"},
        json={
            "customer_email": "broken-email",
            "customer_name": "Unverified Customer",
            "subject": "Headphones stopped working",
            "category": "technical",
            "message": "My headphones stopped working and I cannot verify email.",
            "channel": "web",
            "metadata": {
                "unverified_contact_email": "broken-email",
                "human_verification_required": True,
            },
            "intake_messages": [
                {
                    "sender": "customer",
                    "text": "My headphones stopped working.",
                    "timestamp": "now",
                }
            ],
        },
    )

    assert submit.status_code == 201
    payload = submit.json()
    assert payload["ticket_id"]
    assert payload["order_id"] is None
    metadata = await customer_metadata(payload["customer_id"])
    assert metadata["contact_email_verified"] is False
    assert metadata["raw_contact_email"] == "broken-email"
    assert metadata["human_verification_required"] is True
    state = await first_support_intake_state_for_ticket(payload["ticket_id"])
    assert state["order_verification_status"] == "verification_pending"


@pytest.mark.asyncio
async def test_support_intake_valid_email_without_purchase_is_privacy_safe(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/support/intake/evaluate",
        json={
            "issue_description": "My headphones stopped working.",
            "order_id_unavailable": True,
            "email": f"unknown-{uuid4()}@example.com",
            "product_name": "Demo Headphones",
            "verification_attempts": 1,
            "asked_fields": ["order_number", "email", "product_name"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["email_validation_status"] == "syntax_valid"
    assert payload["customer_verification_status"] == "customer_not_verified"
    assert payload["order_verification_status"] == "ownership_not_verified"
    assert payload["next_required_action"] == "REQUEST_APPROXIMATE_PURCHASE_DATE"
    assert "No account exists" not in payload["customer_safe_message"]
    assert "another customer's order" not in payload["customer_safe_message"]
    assert payload["internal_reason"] == "email_not_matched_to_customer"
    assert "email" not in payload["missing_fields"]
    assert "product_name" not in payload["missing_fields"]


@pytest.mark.asyncio
async def test_support_intake_accepts_order_number_remembered_later(
    async_client: AsyncClient,
) -> None:
    customer_user = await create_user(
        async_client,
        email=f"customer-{uuid4()}@example.com",
        full_name="Amina Rahman",
    )
    customer = await create_customer(
        async_client,
        user_id=customer_user["id"],
    )
    order = await create_order(
        async_client,
        customer_id=customer["id"],
        order_number=f"ORD-{uuid4()}",
    )

    response = await async_client.post(
        "/support/intake/evaluate",
        json={
            "issue_description": "My headphones stopped working.",
            "order_id_unavailable": True,
            "order_number": order["order_number"],
            "email": customer_user["email"],
            "product_name": "Demo Headphones",
            "verification_attempts": 1,
            "asked_fields": ["order_number", "email", "product_name"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["next_required_action"] == "CONFIRM_VERIFIED_ORDER"
    assert payload["order_verification_status"] == "order_verified"
    assert payload["verified_fields"]["order_id"] == order["id"]


@pytest.mark.asyncio
async def test_support_request_is_idempotent_by_header(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_post_intake_processing(**kwargs):  # noqa: ANN003
        return None

    monkeypatch.setattr(
        support_request_service,
        "run_support_request_post_intake_processing",
        no_post_intake_processing,
    )

    customer_user = await create_user(
        async_client,
        email=f"customer-{uuid4()}@example.com",
        full_name="Amina Rahman",
    )
    customer = await create_customer(
        async_client,
        user_id=customer_user["id"],
    )
    order = await create_order(
        async_client,
        customer_id=customer["id"],
        order_number=f"ORD-{uuid4()}",
    )
    request_key = f"req-{uuid4()}"
    payload = {
        "customer_email": customer_user["email"],
        "customer_name": "Amina Rahman",
        "order_number": order["order_number"],
        "subject": "Damaged headphones refund request",
        "category": "refund",
        "message": "My headphones arrived damaged and I want a refund.",
        "channel": "web",
    }
    counts_before = await count_support_workflow_rows()

    first = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": request_key},
        json=payload,
    )
    second = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": request_key},
        json=payload,
    )
    counts_after_first = await count_support_workflow_rows()
    counts_after_second = await count_support_workflow_rows()

    assert first.status_code == 201
    assert second.status_code == 201
    first_payload = first.json()
    second_payload = second.json()
    assert second_payload["customer_id"] == first_payload["customer_id"]
    assert second_payload["order_id"] == first_payload["order_id"]
    assert second_payload["conversation_id"] == first_payload["conversation_id"]
    assert second_payload["message_id"] == first_payload["message_id"]
    assert second_payload["ticket_id"] == first_payload["ticket_id"]
    assert second_payload["ticket_number"] == first_payload["ticket_number"]
    assert second_payload["agent_run_id"] == first_payload["agent_run_id"]
    assert second_payload["ticket_status"] == first_payload["ticket_status"]
    assert second_payload["workflow_status"] == first_payload["workflow_status"]
    assert first_payload["portal_claim_token"] != second_payload["portal_claim_token"]
    assert second_payload["portal_url"].endswith(second_payload["portal_claim_token"])
    assert counts_after_first["conversations"] == counts_before["conversations"] + 1
    assert counts_after_first["messages"] > counts_before["messages"]
    assert counts_after_first["tickets"] == counts_before["tickets"] + 1
    assert counts_after_first["ticket_lifecycle_events"] == (
        counts_before["ticket_lifecycle_events"]
    )
    assert counts_after_first["agent_runs"] == counts_before["agent_runs"]
    assert counts_after_first["agent_steps"] == counts_before["agent_steps"]
    assert counts_after_first["approvals"] >= counts_before["approvals"]
    assert counts_after_first["notifications"] >= counts_before["notifications"]
    assert counts_after_second == counts_after_first
    assert await count_messages_for_ticket(first_payload["ticket_id"]) == (
        counts_after_first["messages"] - counts_before["messages"]
    )
    assert await count_messages_for_idempotency_key(
        f"tenant:{LEGACY_TENANT_ID}:{request_key}"
    ) == 1
    assert await count_portal_claims_for_ticket(first_payload["ticket_id"]) == 2


@pytest.mark.asyncio
async def test_support_request_preserves_intake_state_after_reload(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"req-{uuid4()}"},
        json={
            "customer_email": f"reload-{uuid4()}@example.com",
            "customer_name": "Reload Customer",
            "subject": "Headphones stopped working",
            "category": "technical",
            "message": "My headphones stopped working and I cannot find the order ID.",
            "channel": "web",
            "intake_messages": [
                {
                    "sender": "customer",
                    "text": "My headphones stopped working.",
                    "timestamp": "now",
                },
                {
                    "sender": "assistant",
                    "text": "Could you share the order ID for this purchase?",
                    "timestamp": "now",
                },
                {
                    "sender": "customer",
                    "text": "I cannot find it.",
                    "timestamp": "now",
                },
            ],
        },
    )

    assert response.status_code == 201
    state = await first_support_intake_state_for_ticket(response.json()["ticket_id"])
    assert state["order_verification_status"] == "verification_pending"
    assert state["next_required_action"] == "HUMAN_HANDOFF"
    assert state["known_fields"]["issue_description"].startswith("My headphones")


@pytest.mark.asyncio
async def test_support_request_survives_ai_workflow_failure(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.agent_workflow import AgentWorkflowService

    async def fail_workflow(*args, **kwargs):  # noqa: ANN002, ANN003
        raise RuntimeError("simulated workflow outage")

    monkeypatch.setattr(
        AgentWorkflowService,
        "process_ticket",
        fail_workflow,
    )
    customer_user = await create_user(
        async_client,
        email=f"customer-{uuid4()}@example.com",
        full_name="Amina Rahman",
    )
    customer = await create_customer(
        async_client,
        user_id=customer_user["id"],
    )
    order = await create_order(
        async_client,
        customer_id=customer["id"],
        order_number=f"ORD-{uuid4()}",
    )

    response = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"req-{uuid4()}"},
        json={
            "customer_email": customer_user["email"],
            "customer_name": "Amina Rahman",
            "order_number": order["order_number"],
            "subject": "Damaged headphones refund request",
            "category": "refund",
            "message": "My headphones arrived damaged and I want a refund.",
            "channel": "web",
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["agent_run_id"] is None
    assert payload["workflow_status"] == "queued"
    assert payload["ticket_id"]
    assert await wait_until(
        lambda: count_staff_failure_messages_for_ticket(payload["ticket_id"])
    )
    assert await count_messages_for_ticket(payload["ticket_id"]) >= 2

    claim_response = await async_client.post(
        "/customer/portal/claims/exchange",
        json={"token": payload["portal_claim_token"]},
    )
    assert claim_response.status_code == 200
    token = claim_response.json()["access_token"]
    ticket_response = await async_client.get(
        f"/customer/tickets/{payload['ticket_id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ticket_response.status_code == 200
    assert ticket_response.json()["ticket_id"] == payload["ticket_id"]


@pytest.mark.asyncio
async def test_support_request_handoff_preserves_collected_context_on_ai_failure(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.agent_workflow import AgentWorkflowService

    async def fail_workflow(*args, **kwargs):  # noqa: ANN002, ANN003
        raise RuntimeError("simulated drafting outage")

    monkeypatch.setattr(AgentWorkflowService, "process_ticket", fail_workflow)

    response = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"req-{uuid4()}"},
        json={
            "customer_email": f"handoff-{uuid4()}@example.com",
            "customer_name": "Handoff Customer",
            "subject": "Headphones stopped working",
            "category": "technical",
            "message": "My headphones stopped working and I cannot find the order ID.",
            "channel": "web",
            "metadata": {
                "provided_product_name": "Demo Headphones",
                "order_id_unavailable": True,
                "verification_attempts": {"order_recovery": 2},
                "internal_verification_reason": "no_order_candidates",
            },
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["workflow_status"] == "queued"
    state = await first_support_intake_state_for_ticket(payload["ticket_id"])
    assert state["order_verification_status"] == "verification_pending"
    assert state["verified_fields"]["email_syntax"] is True
    assert await wait_until(
        lambda: count_staff_failure_messages_for_ticket(payload["ticket_id"])
    )


@pytest.mark.asyncio
async def test_support_request_records_assignment_failure(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fail_auto_assignment(
        self,
        *,
        ticket_id,
        actor_user_id,
        explicit_queue_id=None,
        reason=None,
    ):
        raise BusinessRuleError("No eligible agent is available.")

    monkeypatch.setattr(
        AssignmentService,
        "assign_ticket_automatically",
        fail_auto_assignment,
    )

    customer_user = await create_user(
        async_client,
        email=f"customer-{uuid4()}@example.com",
        full_name="Amina Rahman",
    )
    customer = await create_customer(
        async_client,
        user_id=customer_user["id"],
    )
    order = await create_order(
        async_client,
        customer_id=customer["id"],
        order_number=f"ORD-{uuid4()}",
    )

    response = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"req-{uuid4()}"},
        json={
            "customer_email": customer_user["email"],
            "customer_name": "Amina Rahman",
            "order_number": order["order_number"],
            "subject": "Damaged headphones refund request",
            "category": "refund",
            "message": "My headphones arrived damaged and I want a refund.",
            "channel": "web",
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert await wait_until(
        lambda: count_assignment_failures_for_ticket(payload["ticket_id"])
    )


@pytest.mark.asyncio
async def test_customer_cannot_access_another_customers_support_ticket(
    async_client: AsyncClient,
) -> None:
    first = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"req-{uuid4()}"},
        json={
            "customer_email": f"first-{uuid4()}@example.com",
            "customer_name": "First Customer",
            "subject": "First headphones issue",
            "category": "technical",
            "message": "My headphones stopped working.",
            "channel": "web",
        },
    )
    second = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"req-{uuid4()}"},
        json={
            "customer_email": f"second-{uuid4()}@example.com",
            "customer_name": "Second Customer",
            "subject": "Second headphones issue",
            "category": "technical",
            "message": "My headphones stopped working too.",
            "channel": "web",
        },
    )

    assert first.status_code == 201
    assert second.status_code == 201

    claim_response = await async_client.post(
        "/customer/portal/claims/exchange",
        json={"token": first.json()["portal_claim_token"]},
    )
    assert claim_response.status_code == 200
    token = claim_response.json()["access_token"]

    unauthorized = await async_client.get(
        f"/customer/tickets/{second.json()['ticket_id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert unauthorized.status_code == 404


@pytest.mark.asyncio
async def test_support_request_rejects_foreign_order(
    async_client: AsyncClient,
) -> None:
    order_owner_user = await create_user(
        async_client,
        email=f"owner-{uuid4()}@example.com",
        full_name="Order Owner",
    )
    order_owner_customer = await create_customer(
        async_client,
        user_id=order_owner_user["id"],
    )
    order = await create_order(
        async_client,
        customer_id=order_owner_customer["id"],
        order_number=f"ORD-{uuid4()}",
    )

    response = await async_client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"req-{uuid4()}"},
        json={
            "customer_email": f"other-{uuid4()}@example.com",
            "customer_name": "Different Customer",
            "order_number": order["order_number"],
            "subject": "Refund request",
            "category": "refund",
            "message": "This order should not match another customer.",
            "channel": "web",
        },
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "The order does not belong to the specified customer.",
    }
