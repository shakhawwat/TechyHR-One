from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.api.v1.assignments import _active_workloads_for_profiles
from app.core.database import AsyncSessionLocal
from app.models.agent_queue_membership import AgentQueueMembership
from app.models.customer import Customer
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import Tenant, TenantMembership, TenantMembershipRole
from app.models.ticket import Ticket
from app.models.ticket_assignment import TicketAssignment
from app.models.user import User, UserRole
from app.services.analytics_trends import TicketTrendService
from app.services.workforce_analytics import WorkforceAnalyticsService


async def _user(session, *, role=UserRole.SUPPORT_AGENT, active=True, label="user") -> User:
    user = User(
        email=f"{label}-{uuid4()}@example.com",
        hashed_password="not-used",
        full_name=f"{label.title()} User",
        role=role,
        is_active=active,
    )
    session.add(user)
    await session.flush()
    return user


async def _profile(
    session,
    *,
    tenant: Tenant,
    user: User,
    capacity: int | None,
    assignable: bool = True,
    availability: str = "available",
    on_shift: bool = True,
) -> SupportAgentProfile:
    tenant_role = (
        TenantMembershipRole.CUSTOMER
        if user.role == UserRole.CUSTOMER
        else TenantMembershipRole.SUPPORT_AGENT
    )
    session.add(
        TenantMembership(
            tenant_id=tenant.id,
            user_id=user.id,
            role=tenant_role,
            is_active=on_shift,
        )
    )
    profile = SupportAgentProfile(
        tenant_id=tenant.id,
        user_id=user.id,
        max_active_assignments=capacity,
        is_assignable=assignable,
        availability_status=availability,
        current_shift_started_at=datetime.now(timezone.utc) if on_shift else None,
    )
    session.add(profile)
    await session.flush()
    return profile


async def _queue(session, *, tenant: Tenant, name: str, capacity: int) -> SupportQueue:
    queue = SupportQueue(
        tenant_id=tenant.id,
        name=name,
        display_name=name.replace("_", " ").title(),
        is_active=True,
        requires_supervisor=False,
        max_active_assignments_per_agent=capacity,
    )
    session.add(queue)
    await session.flush()
    return queue


async def _membership(
    session,
    *,
    profile: SupportAgentProfile,
    queue: SupportQueue,
    active: bool = True,
    skill: str = "standard",
) -> AgentQueueMembership:
    membership = AgentQueueMembership(
        agent_profile_id=profile.id,
        queue_id=queue.id,
        skill_level=skill,
        responsibility_type="primary",
        is_active=active,
    )
    session.add(membership)
    await session.flush()
    return membership


async def _customer(session, *, tenant: Tenant) -> Customer:
    user = await _user(
        session,
        role=UserRole.CUSTOMER,
        label="customer",
    )
    customer = Customer(
        tenant_id=tenant.id,
        user_id=user.id,
        metadata_json={},
    )
    session.add(customer)
    await session.flush()
    return customer


async def _active_assignment(
    session,
    *,
    tenant: Tenant,
    customer: Customer,
    queue: SupportQueue,
    profile: SupportAgentProfile,
    number: str,
) -> TicketAssignment:
    ticket = Ticket(
        tenant_id=tenant.id,
        customer_id=customer.id,
        ticket_number=number,
        subject="Workforce analytics test ticket",
    )
    session.add(ticket)
    await session.flush()
    assignment = TicketAssignment(
        ticket_id=ticket.id,
        queue_id=queue.id,
        agent_profile_id=profile.id,
        assignment_source="manual",
        status="active",
    )
    session.add(assignment)
    await session.flush()
    return assignment


@pytest.mark.asyncio
async def test_workforce_metrics_are_grouped_correct_and_tenant_scoped() -> None:
    async with AsyncSessionLocal() as session:
        transaction = await session.begin()
        try:
            tenant_a = Tenant(name=f"Tenant A {uuid4()}", slug=f"tenant-a-{uuid4()}")
            tenant_b = Tenant(name=f"Tenant B {uuid4()}", slug=f"tenant-b-{uuid4()}")
            session.add_all([tenant_a, tenant_b])
            await session.flush()

            queue_a = await _queue(
                session,
                tenant=tenant_a,
                name="general_support",
                capacity=6,
            )
            queue_b = await _queue(
                session,
                tenant=tenant_a,
                name="shipping_support",
                capacity=4,
            )
            foreign_queue = await _queue(
                session,
                tenant=tenant_b,
                name="general_support",
                capacity=20,
            )

            user_one = await _user(session, label="agent-one")
            user_two = await _user(session, label="agent-two")
            inactive_user = await _user(session, label="inactive", active=False)
            nonassignable_user = await _user(session, label="nonassignable")
            inactive_membership_user = await _user(session, label="inactive-membership")
            foreign_user = await _user(session, label="foreign")

            profile_one = await _profile(
                session,
                tenant=tenant_a,
                user=user_one,
                capacity=3,
            )
            profile_two = await _profile(
                session,
                tenant=tenant_a,
                user=user_two,
                capacity=10,
                availability="busy",
            )
            inactive_profile = await _profile(
                session,
                tenant=tenant_a,
                user=inactive_user,
                capacity=8,
            )
            nonassignable_profile = await _profile(
                session,
                tenant=tenant_a,
                user=nonassignable_user,
                capacity=8,
                assignable=False,
            )
            inactive_membership_profile = await _profile(
                session,
                tenant=tenant_a,
                user=inactive_membership_user,
                capacity=8,
            )
            foreign_profile = await _profile(
                session,
                tenant=tenant_b,
                user=foreign_user,
                capacity=20,
            )

            await _membership(session, profile=profile_one, queue=queue_a)
            await _membership(session, profile=profile_two, queue=queue_a)
            await _membership(session, profile=profile_two, queue=queue_b)
            await _membership(session, profile=inactive_profile, queue=queue_a)
            await _membership(session, profile=nonassignable_profile, queue=queue_a)
            await _membership(
                session,
                profile=inactive_membership_profile,
                queue=queue_a,
                active=False,
            )
            await _membership(session, profile=foreign_profile, queue=foreign_queue)

            customer_a = await _customer(session, tenant=tenant_a)
            customer_b = await _customer(session, tenant=tenant_b)
            await _active_assignment(
                session,
                tenant=tenant_a,
                customer=customer_a,
                queue=queue_a,
                profile=profile_one,
                number=f"A-{uuid4()}",
            )
            await _active_assignment(
                session,
                tenant=tenant_a,
                customer=customer_a,
                queue=queue_a,
                profile=profile_one,
                number=f"A-{uuid4()}",
            )
            await _active_assignment(
                session,
                tenant=tenant_b,
                customer=customer_b,
                queue=foreign_queue,
                profile=foreign_profile,
                number=f"B-{uuid4()}",
            )

            workloads = await _active_workloads_for_profiles(
                session,
                [profile_one.id, profile_two.id],
            )
            assert workloads == {profile_one.id: 2}

            service = WorkforceAnalyticsService(session)
            queue_data = await service.queue_metrics(tenant_id=tenant_a.id)
            queue_metrics = {
                item["queue_name"]: item for item in queue_data["queues"]
            }

            general = queue_metrics["general_support"]
            assert general["active_assignments"] == 2
            assert general["eligible_agents"] == 2
            assert general["available_agents"] == 1
            assert general["busy_agents"] == 1
            assert general["capacity_total"] == 9
            assert general["capacity_used"] == 2
            assert general["capacity_remaining"] == 7
            assert general["unassigned_waiting"] == 0

            shipping = queue_metrics["shipping_support"]
            assert shipping["active_assignments"] == 0
            assert shipping["eligible_agents"] == 1
            assert shipping["capacity_total"] == 4
            assert shipping["capacity_remaining"] == 4

            assert len(queue_metrics) == 2
            assert all(item["capacity_total"] < 20 for item in queue_metrics.values())

            agent_data = await service.agent_metrics(tenant_id=tenant_a.id)
            by_profile = {
                item["agent_profile_id"]: item for item in agent_data["agents"]
            }
            assert by_profile[profile_one.id]["active_assignments"] == 2
            assert by_profile[profile_one.id]["remaining_capacity"] == 1
            assert by_profile[profile_two.id]["active_assignments"] == 0
            assert foreign_profile.id not in by_profile
        finally:
            await transaction.rollback()


@pytest.mark.asyncio
async def test_ticket_trends_return_real_daily_buckets_without_cross_tenant_data() -> None:
    async with AsyncSessionLocal() as session:
        transaction = await session.begin()
        try:
            tenant_a = Tenant(name=f"Trend A {uuid4()}", slug=f"trend-a-{uuid4()}")
            tenant_b = Tenant(name=f"Trend B {uuid4()}", slug=f"trend-b-{uuid4()}")
            session.add_all([tenant_a, tenant_b])
            await session.flush()
            customer_a = await _customer(session, tenant=tenant_a)
            customer_b = await _customer(session, tenant=tenant_b)

            now = datetime.now(timezone.utc)
            created_day = now - timedelta(days=2)
            resolved_day = now - timedelta(days=1)
            tickets = [
                Ticket(
                    tenant_id=tenant_a.id,
                    customer_id=customer_a.id,
                    ticket_number=f"TA-{uuid4()}",
                    subject="Trend ticket one",
                    created_at=created_day,
                    resolved_at=resolved_day,
                ),
                Ticket(
                    tenant_id=tenant_a.id,
                    customer_id=customer_a.id,
                    ticket_number=f"TA-{uuid4()}",
                    subject="Trend ticket two",
                    created_at=created_day,
                ),
                Ticket(
                    tenant_id=tenant_b.id,
                    customer_id=customer_b.id,
                    ticket_number=f"TB-{uuid4()}",
                    subject="Foreign trend ticket",
                    created_at=created_day,
                    resolved_at=resolved_day,
                ),
            ]
            session.add_all(tickets)
            await session.flush()

            data = await TicketTrendService(session).trends(
                tenant_id=tenant_a.id,
                start_at=now - timedelta(days=7),
                end_at=now + timedelta(days=1),
            )

            assert data["creation_trend"] == [
                {"date": created_day.date().isoformat(), "count": 2}
            ]
            assert data["resolution_trend"] == [
                {"date": resolved_day.date().isoformat(), "count": 1}
            ]
        finally:
            await transaction.rollback()
