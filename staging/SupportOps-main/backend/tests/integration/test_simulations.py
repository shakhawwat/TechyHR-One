import os
import uuid
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.agent_queue_membership import AgentQueueMembership
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.knowledge_document import KnowledgeDocument
from app.models.message import Message
from app.models.order import Order
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import LEGACY_TENANT_ID, Tenant, TenantMembership, TenantStatus
from app.models.ticket import Ticket
from app.models.ticket_assignment import TicketAssignment
from app.models.user import User
from app.simulation.consistency import run_consistency_audit
from app.simulation.runner import SimulationRunner
from app.simulation.security import run_security_verification
from app.simulation.seed import resolve_seed_tenant, seed_organization


async def _create_simulation_tenant(session, *, label: str) -> Tenant:
    tenant = Tenant(
        name=f"Simulation Tenant {label}",
        slug=f"simulation-seed-{label.lower()}-{uuid.uuid4()}",
        status=TenantStatus.ACTIVE,
    )
    session.add(tenant)
    await session.commit()
    await session.refresh(tenant)
    return tenant


async def _count_for_tenant(session, model, tenant_id: uuid.UUID) -> int:
    return (
        await session.execute(
            select(func.count()).select_from(model).where(
                model.tenant_id == tenant_id
            )
        )
    ).scalar_one()


@pytest.mark.asyncio
async def test_simulation_endpoints_role_gating(
    async_client: AsyncClient,
    async_anonymous_client: AsyncClient,
) -> None:
    with patch.dict(os.environ, {"SIMULATION_MODE": "true"}):
        agent_payload = {
            "email": f"agent-{uuid.uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Agent User",
            "role": "support_agent",
        }
        res_agent = await async_client.post("/users", json=agent_payload)
        assert res_agent.status_code == 201

        login_res = await async_anonymous_client.post(
            "/auth/login",
            data={
                "username": agent_payload["email"],
                "password": agent_payload["password"],
            },
        )
        assert login_res.status_code == 200
        agent_token = login_res.json()["access_token"]

        create_res = await async_anonymous_client.post(
            "/simulations",
            json={"name": "Test Simulation", "seed": 2026},
            headers={"Authorization": f"Bearer {agent_token}"},
        )
        assert create_res.status_code == 403

        create_res_admin = await async_client.post(
            "/simulations",
            json={"name": "Admin Simulation", "seed": 2026},
        )
        assert create_res_admin.status_code == 201
        sim = create_res_admin.json()
        assert sim["name"] == "Admin Simulation"
        assert sim["status"] == "pending"


@pytest.mark.asyncio
async def test_simulation_disabled_when_mode_off(
    async_client: AsyncClient,
) -> None:
    with patch.dict(os.environ, {"SIMULATION_MODE": "false"}):
        create_res = await async_client.post(
            "/simulations",
            json={"name": "Admin Simulation", "seed": 2026},
        )
        assert create_res.status_code == 404


@pytest.mark.asyncio
async def test_simulation_seed_resolves_selected_tenant_and_rejects_unknown_slug() -> None:
    async with AsyncSessionLocal() as session:
        tenant = await _create_simulation_tenant(session, label="Resolve")

        resolved = await resolve_seed_tenant(session, tenant.slug)
        assert resolved.id == tenant.id

        legacy = await resolve_seed_tenant(session, None)
        assert legacy.id == LEGACY_TENANT_ID

        with pytest.raises(ValueError, match="was not found"):
            await resolve_seed_tenant(
                session,
                f"missing-simulation-tenant-{uuid.uuid4()}",
            )


@pytest.mark.asyncio
async def test_simulation_seed_is_tenant_scoped_and_idempotent() -> None:
    with patch.dict(os.environ, {"SIMULATION_MODE": "true"}):
        async with AsyncSessionLocal() as session:
            tenant_a = await _create_simulation_tenant(session, label="A")
            tenant_b = await _create_simulation_tenant(session, label="B")

            summary_a = await seed_organization(
                session,
                seed=2026,
                tenant_id=tenant_a.id,
            )
            await seed_organization(
                session,
                seed=2026,
                tenant_id=tenant_b.id,
            )
            summary_after_second_a_run = await seed_organization(
                session,
                seed=2026,
                tenant_id=tenant_a.id,
            )

            assert summary_a.tenant_id == tenant_a.id
            assert summary_a.queue_count == 8
            assert summary_a.knowledge_document_count == 3
            assert summary_a.customer_count == 30
            assert summary_a.order_count == 30
            assert summary_a.demo_conversation_count == 3
            assert summary_after_second_a_run == summary_a

            assert await _count_for_tenant(session, SupportQueue, tenant_a.id) == 8
            assert await _count_for_tenant(session, SupportQueue, tenant_b.id) == 8
            assert (
                await _count_for_tenant(session, KnowledgeDocument, tenant_a.id)
                == 3
            )
            assert (
                await _count_for_tenant(session, KnowledgeDocument, tenant_b.id)
                == 3
            )
            assert await _count_for_tenant(session, Customer, tenant_a.id) == 30
            assert await _count_for_tenant(session, Customer, tenant_b.id) == 30
            assert await _count_for_tenant(session, Order, tenant_a.id) == 30
            assert await _count_for_tenant(session, Order, tenant_b.id) == 30
            assert await _count_for_tenant(session, Ticket, tenant_a.id) == 3
            assert await _count_for_tenant(session, Ticket, tenant_b.id) == 3

            queue_a = (
                await session.execute(
                    select(SupportQueue).where(
                        SupportQueue.tenant_id == tenant_a.id,
                        SupportQueue.name == "shipping_support",
                    )
                )
            ).scalar_one()
            queue_b = (
                await session.execute(
                    select(SupportQueue).where(
                        SupportQueue.tenant_id == tenant_b.id,
                        SupportQueue.name == "shipping_support",
                    )
                )
            ).scalar_one()
            assert queue_a.id != queue_b.id

            customer_a = (
                await session.execute(
                    select(Customer).where(
                        Customer.tenant_id == tenant_a.id,
                        Customer.external_customer_id == "EXT-CUST-1001",
                    )
                )
            ).scalar_one()
            customer_b = (
                await session.execute(
                    select(Customer).where(
                        Customer.tenant_id == tenant_b.id,
                        Customer.external_customer_id == "EXT-CUST-1001",
                    )
                )
            ).scalar_one()
            assert customer_a.id != customer_b.id
            assert customer_a.user_id == customer_b.user_id

            order_a = (
                await session.execute(
                    select(Order).where(
                        Order.tenant_id == tenant_a.id,
                        Order.order_number == "ORD-1001",
                    )
                )
            ).scalar_one()
            order_b = (
                await session.execute(
                    select(Order).where(
                        Order.tenant_id == tenant_b.id,
                        Order.order_number == "ORD-1001",
                    )
                )
            ).scalar_one()
            assert order_a.id != order_b.id
            assert order_a.customer_id == customer_a.id
            assert order_b.customer_id == customer_b.id

            staff_user_ids = (
                await session.execute(
                    select(User.id).where(
                        User.email.in_(
                            (
                                "simulation-admin@example.com",
                                "simulation-supervisor@example.com",
                                "simulation-agent-1@example.com",
                                "simulation-agent-2@example.com",
                                "simulation-agent-3@example.com",
                            )
                        )
                    )
                )
            ).scalars().all()
            assert (
                await session.execute(
                    select(func.count())
                    .select_from(TenantMembership)
                    .where(
                        TenantMembership.tenant_id == tenant_a.id,
                        TenantMembership.user_id.in_(staff_user_ids),
                        TenantMembership.is_active.is_(True),
                    )
                )
            ).scalar_one() == 5

            profile_ids = (
                await session.execute(
                    select(SupportAgentProfile.id).where(
                        SupportAgentProfile.tenant_id == tenant_a.id,
                        SupportAgentProfile.user_id.in_(staff_user_ids),
                    )
                )
            ).scalars().all()
            assert len(profile_ids) == 5
            assert (
                await session.execute(
                    select(func.count())
                    .select_from(AgentQueueMembership)
                    .where(
                        AgentQueueMembership.agent_profile_id.in_(profile_ids),
                        AgentQueueMembership.queue_id.in_(
                            select(SupportQueue.id).where(
                                SupportQueue.tenant_id == tenant_a.id
                            )
                        ),
                    )
                )
            ).scalar_one() == 13

            request_messages = (
                await session.execute(
                    select(Message)
                    .join(Conversation, Message.conversation_id == Conversation.id)
                    .join(Ticket, Conversation.ticket_id == Ticket.id)
                    .where(
                        Ticket.tenant_id == tenant_a.id,
                        Message.message_metadata[
                            "support_request_idempotency_key"
                        ].as_string().like(
                            f"tenant:{tenant_a.id}:seed-agent-ticket-%"
                        ),
                    )
                )
            ).scalars().all()
            assert len(request_messages) == 3
            assert all(
                str(tenant_a.id) in message.message_metadata[
                    "support_request_idempotency_key"
                ]
                for message in request_messages
            )


async def cleanup_simulation_data(session) -> None:
    from sqlalchemy import delete, select
    from app.models.customer import Customer
    from app.models.user import User
    from app.models.ticket import Ticket
    from app.models.ticket_response_draft import TicketResponseDraft
    from app.models.approval_request import ApprovalRequest
    from app.models.agent_step import AgentStep
    from app.models.agent_run import AgentRun
    from app.models.ticket_assignment import TicketAssignment
    from app.models.ticket_assignment_event import TicketAssignmentEvent
    from app.models.ticket_lifecycle_event import TicketLifecycleEvent
    from app.models.notification import Notification
    from app.models.message import Message
    from app.models.conversation import Conversation
    from app.models.order import Order
    from app.models.order_item import OrderItem
    from app.models.shipment_event import ShipmentEvent

    # Get customer user IDs
    cust_users_stmt = select(User.id).where(User.email.like("customer-%@example.com"))
    cust_user_ids = set((await session.execute(cust_users_stmt)).scalars().all())

    external_ids = [f"EXT-CUST-{1000 + i}" for i in range(1, 31)]
    cust_ids_stmt = select(Customer.id, Customer.user_id).where(
        (Customer.user_id.in_(cust_user_ids))
        | (Customer.external_customer_id.in_(external_ids))
    )
    customer_rows = (await session.execute(cust_ids_stmt)).all()
    cust_ids = [row[0] for row in customer_rows]
    cust_user_ids.update(row[1] for row in customer_rows)
    if not cust_ids:
        if cust_user_ids:
            await session.execute(delete(User).where(User.id.in_(cust_user_ids)))
        await session.commit()
        return

    order_ids_stmt = select(Order.id).where(Order.customer_id.in_(cust_ids))
    order_ids = (await session.execute(order_ids_stmt)).scalars().all()

    # Get tickets
    tickets_stmt = select(Ticket.id).where(Ticket.customer_id.in_(cust_ids))
    ticket_ids = (await session.execute(tickets_stmt)).scalars().all()

    if ticket_ids:
        # Delete drafts
        await session.execute(delete(TicketResponseDraft).where(TicketResponseDraft.ticket_id.in_(ticket_ids)))

        # Delete approvals, agent steps, agent runs
        ar_ids_stmt = select(AgentRun.id).where(AgentRun.ticket_id.in_(ticket_ids))
        ar_ids = (await session.execute(ar_ids_stmt)).scalars().all()
        if ar_ids:
            await session.execute(delete(ApprovalRequest).where(ApprovalRequest.agent_run_id.in_(ar_ids)))
            await session.execute(delete(AgentStep).where(AgentStep.agent_run_id.in_(ar_ids)))
            await session.execute(delete(AgentRun).where(AgentRun.id.in_(ar_ids)))

        # Delete assignments
        await session.execute(delete(TicketAssignmentEvent).where(TicketAssignmentEvent.ticket_id.in_(ticket_ids)))
        await session.execute(delete(TicketAssignment).where(TicketAssignment.ticket_id.in_(ticket_ids)))

        # Delete lifecycle events
        await session.execute(delete(TicketLifecycleEvent).where(TicketLifecycleEvent.ticket_id.in_(ticket_ids)))

        # Delete notifications
        await session.execute(delete(Notification).where(Notification.ticket_id.in_(ticket_ids)))

        # Delete messages and conversations
        conv_ids_stmt = select(Conversation.id).where(Conversation.ticket_id.in_(ticket_ids))
        conv_ids = (await session.execute(conv_ids_stmt)).scalars().all()
        if conv_ids:
            await session.execute(delete(Message).where(Message.conversation_id.in_(conv_ids)))
            await session.execute(delete(Conversation).where(Conversation.id.in_(conv_ids)))

        # Delete tickets
        await session.execute(delete(Ticket).where(Ticket.id.in_(ticket_ids)))

    if order_ids:
        await session.execute(delete(ShipmentEvent).where(ShipmentEvent.order_id.in_(order_ids)))
        await session.execute(delete(OrderItem).where(OrderItem.order_id.in_(order_ids)))
        await session.execute(delete(Order).where(Order.id.in_(order_ids)))

    await session.execute(delete(Customer).where(Customer.id.in_(cust_ids)))
    if cust_user_ids:
        await session.execute(delete(User).where(User.id.in_(cust_user_ids)))
    await session.commit()


@pytest.mark.asyncio
async def test_simulation_runner_resolves_duplicate_queue_names_by_tenant() -> None:
    with patch.dict(os.environ, {"SIMULATION_MODE": "true"}):
        async with AsyncSessionLocal() as session:
            await cleanup_simulation_data(session)
            tenant_a = await _create_simulation_tenant(session, label="RunnerA")
            tenant_b = await _create_simulation_tenant(session, label="RunnerB")

            await seed_organization(
                session,
                seed=2026,
                tenant_id=tenant_a.id,
            )
            await seed_organization(
                session,
                seed=2026,
                tenant_id=tenant_b.id,
            )

            queue_a = (
                await session.execute(
                    select(SupportQueue).where(
                        SupportQueue.tenant_id == tenant_a.id,
                        SupportQueue.name == "shipping_support",
                    )
                )
            ).scalar_one()
            queue_b = (
                await session.execute(
                    select(SupportQueue).where(
                        SupportQueue.tenant_id == tenant_b.id,
                        SupportQueue.name == "shipping_support",
                    )
                )
            ).scalar_one()
            assert queue_a.id != queue_b.id

            runner = SimulationRunner(session)
            run = await runner.execute_run(
                name="Tenant A Duplicate Queue Resolution",
                seed=2026,
                config={"stop_on_critical_failure": False},
                tenant_id=tenant_a.id,
            )

            assert run.status == "passed"
            tenant_a_queue_ids = (
                await session.execute(
                    select(SupportQueue.id).where(
                        SupportQueue.tenant_id == tenant_a.id,
                    )
                )
            ).scalars().all()
            tenant_b_queue_ids = (
                await session.execute(
                    select(SupportQueue.id).where(
                        SupportQueue.tenant_id == tenant_b.id,
                    )
                )
            ).scalars().all()
            assigned_queue_ids = (
                await session.execute(
                    select(TicketAssignment.queue_id)
                    .join(Ticket, Ticket.id == TicketAssignment.ticket_id)
                    .where(Ticket.tenant_id == tenant_a.id)
                )
            ).scalars().all()

            assert assigned_queue_ids
            assert set(assigned_queue_ids).issubset(set(tenant_a_queue_ids))
            assert set(assigned_queue_ids).isdisjoint(set(tenant_b_queue_ids))


@pytest.mark.asyncio
async def test_full_simulation_run() -> None:
    with patch.dict(os.environ, {"SIMULATION_MODE": "true"}):
        async with AsyncSessionLocal() as session:
            await cleanup_simulation_data(session)
            await seed_organization(
                session,
                seed=2026,
                tenant_id=LEGACY_TENANT_ID,
            )

            runner = SimulationRunner(session)
            run = await runner.execute_run(
                name="Test Runner Execution",
                seed=2026,
                config={"stop_on_critical_failure": False},
                tenant_id=LEGACY_TENANT_ID,
            )
            assert run.status == "passed"

            violations = await run_consistency_audit(session)
            assert violations == []

            sec_violations = await run_security_verification()
            assert sec_violations == []
