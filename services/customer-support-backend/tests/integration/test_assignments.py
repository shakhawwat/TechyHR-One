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
            "email": f"assignment-user-{uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Assignment Test User",
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.json()


def login_as(
    client: TestClient,
    user: dict[str, object],
) -> str:
    response = client.post(
        "/auth/login",
        data={
            "username": user["email"],
            "password": "StrongPassword123!",
        },
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def create_customer(client: TestClient) -> dict[str, object]:
    user = create_user(client)
    response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"ASSIGN-{uuid4()}",
            "metadata_json": {},
        },
    )
    assert response.status_code == 201
    return response.json()


def create_ticket(client: TestClient) -> dict[str, object]:
    customer = create_customer(client)
    response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Need help with billing assignment",
            "category": "payment",
            "priority": "high",
        },
    )
    assert response.status_code == 201
    return response.json()


def ensure_queue(
    client: TestClient,
    *,
    name: str = "billing_support",
    requires_supervisor: bool = False,
    capacity: int = 5,
) -> dict[str, object]:
    list_response = client.get("/assignments/queues")
    assert list_response.status_code == 200
    for queue in list_response.json():
        if queue["name"] == name:
            return queue

    response = client.post(
        "/assignments/queues",
        json={
            "name": name,
            "display_name": name.replace("_", " ").title(),
            "description": "Integration test queue",
            "requires_supervisor": requires_supervisor,
            "max_active_assignments_per_agent": capacity,
        },
    )
    assert response.status_code == 201
    return response.json()


def create_profile_with_membership(
    client: TestClient,
    *,
    queue_id: str,
    role: str = "support_agent",
    skill_level: str = "standard",
    availability_status: str = "available",
    capacity: int = 5,
) -> dict[str, object]:
    user = create_user(client, role=role)
    profile_response = client.post(
        "/assignments/agents",
        json={
            "user_id": user["id"],
            "availability_status": availability_status,
            "is_assignable": True,
            "max_active_assignments": capacity,
            "current_shift_started_at": "2026-07-23T18:17:46.000Z",
        },
    )
    assert profile_response.status_code == 201
    profile = profile_response.json()

    membership_response = client.post(
        f"/assignments/agents/{profile['id']}/queues",
        json={
            "queue_id": queue_id,
            "skill_level": skill_level,
            "is_active": True,
        },
    )
    assert membership_response.status_code == 201, membership_response.text
    return profile


def disable_existing_queue_members(
    client: TestClient,
    *,
    queue_id: str,
) -> None:
    response = client.get("/assignments/agents")
    assert response.status_code == 200
    for profile in response.json():
        if any(
            membership["queue_id"] == queue_id and membership["is_active"]
            for membership in profile["queue_memberships"]
        ):
            patch_response = client.patch(
                f"/assignments/agents/{profile['id']}",
                json={"is_assignable": False},
            )
            assert patch_response.status_code == 200


def cancel_existing_waiting_entries_for_queue(queue_id: str) -> None:
    import asyncio
    from uuid import UUID

    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal
    from app.models.ticket_queue_entry import TicketQueueEntry

    async def cancel_waiting_entries() -> None:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(TicketQueueEntry).where(
                    TicketQueueEntry.queue_id == UUID(queue_id),
                    TicketQueueEntry.status == "waiting",
                )
            )
            for entry in result.scalars().all():
                entry.status = "cancelled"
            await session.commit()

    asyncio.run(cancel_waiting_entries())


def test_supervisor_can_create_queue_and_duplicate_is_rejected(
    client: TestClient,
) -> None:
    name = "general_support"
    existing = [
        queue
        for queue in client.get("/assignments/queues").json()
        if queue["name"] == name
    ]
    if not existing:
        response = client.post(
            "/assignments/queues",
            json={
                "name": name,
                "display_name": "General Support",
                "description": "General queue",
                "max_active_assignments_per_agent": 5,
            },
        )
        assert response.status_code == 201

    duplicate_response = client.post(
        "/assignments/queues",
        json={
            "name": name,
            "display_name": "General Support",
            "description": "Duplicate queue",
            "max_active_assignments_per_agent": 5,
        },
    )
    assert duplicate_response.status_code == 409


def test_customer_cannot_create_queue(
    client: TestClient,
) -> None:
    customer = create_user(client)
    original_auth = client.headers.get("Authorization")
    client.headers.update({"Authorization": f"Bearer {login_as(client, customer)}"})

    response = client.post(
        "/assignments/queues",
        json={
            "name": "shipping_support",
            "display_name": "Shipping Support",
            "description": "Forbidden",
        },
    )

    assert response.status_code == 403
    if original_auth is not None:
        client.headers.update({"Authorization": original_auth})


def test_supervisor_can_create_agent_profile_and_membership(
    client: TestClient,
) -> None:
    queue = ensure_queue(client, name="shipping_support")
    profile = create_profile_with_membership(
        client,
        queue_id=queue["id"],
        skill_level="trainee",
    )

    response = client.get(f"/assignments/agents/{profile['id']}")

    assert response.status_code == 200
    assert response.json()["availability_status"] == "available"
    assert response.json()["queue_memberships"][0]["queue_id"] == queue["id"]


def test_customer_cannot_have_agent_profile(
    client: TestClient,
) -> None:
    user = create_user(client)

    response = client.post(
        "/assignments/agents",
        json={
            "user_id": user["id"],
            "availability_status": "available",
            "is_assignable": True,
        },
    )

    assert response.status_code == 404


def test_manual_assignment_is_idempotent_and_creates_history(
    client: TestClient,
) -> None:
    queue = ensure_queue(client, name="billing_support")
    profile = create_profile_with_membership(
        client,
        queue_id=queue["id"],
        skill_level="standard",
    )
    ticket = create_ticket(client)
    before_priority = ticket["priority"]

    payload = {
        "queue_id": queue["id"],
        "agent_profile_id": profile["id"],
        "reason": "Manual routing test",
    }
    first_response = client.post(
        f"/assignments/tickets/{ticket['id']}/manual-assign",
        json=payload,
    )

    second_response = client.post(
        f"/assignments/tickets/{ticket['id']}/manual-assign",
        json=payload,
    )
    history_response = client.get(
        f"/assignments/tickets/{ticket['id']}/history"
    )
    ticket_response = client.get(f"/tickets/{ticket['id']}")

    assert first_response.status_code == 200
    assert first_response.json()["created"] is True
    assert second_response.status_code == 200
    assert second_response.json()["created"] is False
    assert second_response.json()["id"] == first_response.json()["id"]
    assert history_response.status_code == 200
    assert len(history_response.json()) == 1
    assert history_response.json()[0]["event_type"] == "assigned"
    assert ticket_response.json()["status"] == "assigned"
    assert ticket_response.json()["priority"] == before_priority


def test_conflicting_manual_assignment_returns_409(
    client: TestClient,
) -> None:
    queue = ensure_queue(client, name="refund_review")
    first_profile = create_profile_with_membership(
        client,
        queue_id=queue["id"],
        skill_level="standard",
    )
    second_profile = create_profile_with_membership(
        client,
        queue_id=queue["id"],
        skill_level="senior",
    )
    ticket = create_ticket(client)

    first_response = client.post(
        f"/assignments/tickets/{ticket['id']}/manual-assign",
        json={
            "queue_id": queue["id"],
            "agent_profile_id": first_profile["id"],
        },
    )
    conflict_response = client.post(
        f"/assignments/tickets/{ticket['id']}/manual-assign",
        json={
            "queue_id": queue["id"],
            "agent_profile_id": second_profile["id"],
        },
    )

    assert first_response.status_code == 200
    assert conflict_response.status_code == 409


def test_auto_assignment_with_explicit_queue_selects_lowest_workload(
    client: TestClient,
) -> None:
    queue = ensure_queue(client, name="returns_team")
    first_profile = create_profile_with_membership(
        client,
        queue_id=queue["id"],
        skill_level="specialist",
    )
    create_profile_with_membership(
        client,
        queue_id=queue["id"],
        skill_level="standard",
    )
    warmup_ticket = create_ticket(client)
    target_ticket = create_ticket(client)

    warmup_response = client.post(
        f"/assignments/tickets/{warmup_ticket['id']}/manual-assign",
        json={
            "queue_id": queue["id"],
            "agent_profile_id": first_profile["id"],
        },
    )
    preview_response = client.post(
        f"/assignments/tickets/{target_ticket['id']}/preview",
        json={"queue_id": queue["id"]},
    )
    auto_response = client.post(
        f"/assignments/tickets/{target_ticket['id']}/auto-assign",
        json={"queue_id": queue["id"]},
    )

    assert warmup_response.status_code == 200
    assert preview_response.status_code == 200
    assert auto_response.status_code == 200
    assert auto_response.json()["agent_profile_id"] == (
        preview_response.json()["selected_agent"]["agent_profile_id"]
    )
    assert auto_response.json()["agent_profile_id"] != first_profile["id"]


def test_queue_and_agent_workload_count_active_assignments(
    client: TestClient,
) -> None:
    queue = ensure_queue(client, name="payment_risk")
    profile = create_profile_with_membership(
        client,
        queue_id=queue["id"],
        skill_level="senior",
    )
    ticket = create_ticket(client)
    assign_response = client.post(
        f"/assignments/tickets/{ticket['id']}/manual-assign",
        json={
            "queue_id": queue["id"],
            "agent_profile_id": profile["id"],
        },
    )
    queue_workload = client.get(
        f"/assignments/queues/{queue['id']}/workload"
    )
    agent_workload = client.get(
        f"/assignments/agents/{profile['id']}/workload"
    )

    assert assign_response.status_code == 200
    assert queue_workload.status_code == 200
    assert queue_workload.json()["active_assignment_count"] >= 1
    assert queue_workload.json()["unassigned_waiting_count"] >= 0
    assert agent_workload.status_code == 200
    assert agent_workload.json()["active_assignments"] == 1


def test_queue_workload_counts_waiting_entries(client: TestClient) -> None:
    queue = ensure_queue(client, name="general_support")
    ticket = create_ticket(client)

    enqueue = client.post(
        f"/assignments/tickets/{ticket['id']}/enqueue",
        json={"queue_id": queue["id"]},
    )
    workload = client.get(f"/assignments/queues/{queue['id']}/workload")

    assert enqueue.status_code == 200
    assert workload.status_code == 200
    assert workload.json()["unassigned_waiting_count"] >= 1


def test_assigned_ticket_cannot_be_enqueued(client: TestClient) -> None:
    queue = ensure_queue(client, name="billing_support")
    profile = create_profile_with_membership(client, queue_id=queue["id"])
    ticket = create_ticket(client)

    assigned = client.post(
        f"/assignments/tickets/{ticket['id']}/manual-assign",
        json={"queue_id": queue["id"], "agent_profile_id": profile["id"]},
    )
    enqueue = client.post(
        f"/assignments/tickets/{ticket['id']}/enqueue",
        json={"queue_id": queue["id"]},
    )

    assert assigned.status_code == 200
    assert enqueue.status_code == 409


def test_auto_assignment_without_capacity_queues_ticket(
    client: TestClient,
) -> None:
    queue = ensure_queue(client, name="shipping_support", capacity=1)
    disable_existing_queue_members(client, queue_id=queue["id"])
    profile = create_profile_with_membership(
        client,
        queue_id=queue["id"],
        skill_level="standard",
        capacity=1,
    )
    first_ticket = create_ticket(client)
    waiting_ticket = create_ticket(client)

    assigned = client.post(
        f"/assignments/tickets/{first_ticket['id']}/manual-assign",
        json={
            "queue_id": queue["id"],
            "agent_profile_id": profile["id"],
        },
    )
    response = client.post(
        f"/assignments/tickets/{waiting_ticket['id']}/auto-assign",
        json={"queue_id": queue["id"]},
    )
    history = client.get(
        f"/assignments/tickets/{waiting_ticket['id']}/history"
    )

    assert assigned.status_code == 200
    assert response.status_code == 409
    events = history.json()
    assert [event["event_type"] for event in events][-2:] == [
        "queue_enqueued",
        "queue_assignment_failed",
    ]
    assert events[-1]["metadata_json"]["reason_code"] == "NO_ELIGIBLE_AGENT"
    assert events[-1]["metadata_json"]["candidate_count"] == 0
    assert "NO_CAPACITY" in events[-1]["metadata_json"]["candidate_exclusion_summary"]


def test_assign_next_prioritizes_urgent_waiting_ticket(
    client: TestClient,
) -> None:
    queue = ensure_queue(client, name="general_support")
    disable_existing_queue_members(client, queue_id=queue["id"])
    profile = create_profile_with_membership(
        client,
        queue_id=queue["id"],
        skill_level="standard",
        capacity=5,
    )
    normal_ticket = create_ticket(client)
    urgent_ticket = create_ticket(client)
    priority_update = client.patch(
        f"/tickets/{urgent_ticket['id']}",
        json={"priority": "urgent"},
    )
    normal_enqueue = client.post(
        f"/assignments/tickets/{normal_ticket['id']}/enqueue",
        json={"queue_id": queue["id"]},
    )
    urgent_enqueue = client.post(
        f"/assignments/tickets/{urgent_ticket['id']}/enqueue",
        json={"queue_id": queue["id"]},
    )
    response = client.post(
        f"/assignments/queues/{queue['id']}/assign-next",
        json={},
    )

    assert priority_update.status_code == 200
    assert normal_enqueue.status_code == 200
    assert urgent_enqueue.status_code == 200
    assert response.status_code == 200
    payload = response.json()
    assert payload["assignment"]["ticket_id"] == urgent_ticket["id"]
    assert payload["assignment"]["agent_profile_id"] == profile["id"]
    assert payload["queue_entry"]["ticket_id"] == urgent_ticket["id"]


def test_terminal_queued_ticket_is_skipped_by_assign_next(
    client: TestClient,
) -> None:
    queue = ensure_queue(client, name="general_support")
    cancel_existing_waiting_entries_for_queue(queue["id"])
    disable_existing_queue_members(client, queue_id=queue["id"])
    profile = create_profile_with_membership(
        client,
        queue_id=queue["id"],
        capacity=5,
    )
    stale_ticket = create_ticket(client)
    valid_ticket = create_ticket(client)
    priority_update = client.patch(
        f"/tickets/{stale_ticket['id']}",
        json={"priority": "urgent"},
    )
    stale_enqueue = client.post(
        f"/assignments/tickets/{stale_ticket['id']}/enqueue",
        json={"queue_id": queue["id"]},
    )
    valid_enqueue = client.post(
        f"/assignments/tickets/{valid_ticket['id']}/enqueue",
        json={"queue_id": queue["id"]},
    )
    triage = client.post(f"/tickets/{stale_ticket['id']}/triage")
    resolve = client.post(
        f"/tickets/{stale_ticket['id']}/resolve",
        json={
            "resolution_code": "answered",
            "resolution_summary": "Resolved before assignment.",
        },
    )
    assign_next = client.post(
        f"/assignments/queues/{queue['id']}/assign-next",
        json={},
    )
    stale_history = client.get(
        f"/assignments/tickets/{stale_ticket['id']}/history"
    )

    assert priority_update.status_code == 200
    assert stale_enqueue.status_code == 200
    assert valid_enqueue.status_code == 200
    assert triage.status_code == 200
    assert resolve.status_code == 200
    assert assign_next.status_code == 200
    assert assign_next.json()["assignment"]["ticket_id"] == valid_ticket["id"]
    assert assign_next.json()["assignment"]["agent_profile_id"] == profile["id"]
    assert any(
        event["event_type"] == "queue_assignment_failed"
        and event["metadata_json"].get("reason_code") == "QUEUE_ENTRY_CANCELLED"
        for event in stale_history.json()
    )


def test_preview_assignment_with_requires_supervisor_explicit_queue(
    client: TestClient,
) -> None:
    import asyncio
    from uuid import UUID
    from app.core.database import AsyncSessionLocal
    from app.models.agent_run import AgentRun, AgentRunStatus

    supervisor = create_user(client, role="supervisor")
    token = login_as(client, supervisor)
    headers = {"Authorization": f"Bearer {token}"}

    customer_user = create_user(client, role="customer")
    customer_token = login_as(client, customer_user)
    cust_headers = {"Authorization": f"Bearer {customer_token}"}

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
            "subject": "Need help",
            "category": "payment",
            "priority": "high",
        },
    )
    assert ticket_response.status_code == 201
    ticket = ticket_response.json()

    # Create conversation
    conv_response = client.post(
        "/conversations",
        headers=headers,
        json={"ticket_id": ticket["id"], "channel": "web_chat"},
    )
    assert conv_response.status_code == 201
    conv = conv_response.json()

    # Create message as customer
    msg_response = client.post(
        "/messages",
        headers=cust_headers,
        json={
            "conversation_id": conv["id"],
            "sender_type": "customer",
            "content": "Need help!",
            "model_generated": False,
            "message_metadata": {},
        },
    )
    assert msg_response.status_code == 201
    msg = msg_response.json()

    queue = ensure_queue(client, name="general_support", requires_supervisor=False)
    profile = create_profile_with_membership(
        client,
        queue_id=queue["id"],
        skill_level="standard",
    )

    async def insert_agent_run():
        async with AsyncSessionLocal() as session:
            run = AgentRun(
                ticket_id=UUID(ticket["id"]),
                conversation_id=UUID(conv["id"]),
                triggering_message_id=UUID(msg["id"]),
                status=AgentRunStatus.WAITING_FOR_APPROVAL,
                intent="refund_request",
                requires_approval=True,
                state_json={
                    "requires_supervisor": True,
                },
            )
            session.add(run)
            await session.commit()

    asyncio.run(insert_agent_run())

    # Call preview with explicit queue
    preview_response = client.post(
        f"/assignments/tickets/{ticket['id']}/preview",
        headers=headers,
        json={"queue_id": queue["id"]},
    )
    assert preview_response.status_code == 200
    data = preview_response.json()
    assert len(data["eligible_agents"]) > 0
    assert any(a["agent_profile_id"] == profile["id"] for a in data["eligible_agents"])
    assert any(
        "Supervisor escalation requires a supervisor-compatible queue" in w
        for w in data["warnings"]
    )
