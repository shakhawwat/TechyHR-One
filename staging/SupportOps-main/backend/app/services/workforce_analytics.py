from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_queue_membership import AgentQueueMembership
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import TenantMembership, TenantMembershipRole
from app.models.ticket_assignment import TicketAssignment
from app.models.ticket_queue_entry import TicketQueueEntry
from app.models.user import User
from app.services.assignment import AssignmentService


class WorkforceAnalyticsService:
    """Query-efficient workforce metrics aligned with assignment semantics.

    This service is read-only. AssignmentService remains authoritative for actual
    routing decisions; this class only reuses its established capacity and skill
    semantics so dashboard metrics do not drift from routing behavior.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.assignment_service = AssignmentService(session)

    async def queue_metrics(self, *, tenant_id: uuid.UUID) -> dict[str, Any]:
        queues = list(
            (
                await self.session.execute(
                    select(SupportQueue)
                    .where(SupportQueue.tenant_id == tenant_id)
                    .order_by(SupportQueue.name)
                )
            )
            .scalars()
            .all()
        )
        if not queues:
            return {"queues": []}

        queue_by_id = {queue.id: queue for queue in queues}
        queue_ids = list(queue_by_id)

        membership_rows = (
            await self.session.execute(
                select(
                    AgentQueueMembership,
                    SupportAgentProfile,
                    User,
                    TenantMembership.role,
                )
                .join(
                    SupportAgentProfile,
                    SupportAgentProfile.id == AgentQueueMembership.agent_profile_id,
                )
                .join(User, User.id == SupportAgentProfile.user_id)
                .join(
                    TenantMembership,
                    (TenantMembership.user_id == SupportAgentProfile.user_id)
                    & (TenantMembership.tenant_id == tenant_id),
                )
                .where(
                    AgentQueueMembership.queue_id.in_(queue_ids),
                    AgentQueueMembership.is_active.is_(True),
                    SupportAgentProfile.tenant_id == tenant_id,
                    TenantMembership.is_active.is_(True),
                )
            )
        ).all()

        profile_ids = list({profile.id for _, profile, _, _ in membership_rows})
        active_by_profile = await self._active_assignments_by_profile(profile_ids)
        active_by_queue = await self._active_assignments_by_queue(queue_ids)
        waiting_by_queue = await self._waiting_by_queue(queue_ids)

        members_by_queue: dict[
            uuid.UUID,
            list[
                tuple[
                    AgentQueueMembership,
                    SupportAgentProfile,
                    User,
                    TenantMembershipRole,
                ]
            ],
        ] = defaultdict(list)
        for membership, profile, user, tenant_role in membership_rows:
            members_by_queue[membership.queue_id].append(
                (membership, profile, user, tenant_role)
            )

        metrics: list[dict[str, Any]] = []
        for queue in queues:
            valid_members: list[tuple[SupportAgentProfile, int]] = []
            available_agents = 0
            busy_agents = 0

            for membership, profile, user, tenant_role in members_by_queue.get(
                queue.id, []
            ):
                if not self._is_static_capacity_member(
                    queue=queue,
                    membership=membership,
                    profile=profile,
                    user=user,
                    tenant_role=tenant_role,
                ):
                    continue

                effective_capacity = self.assignment_service._effective_capacity(
                    profile,
                    queue,
                )
                valid_members.append((profile, effective_capacity))

                if profile.current_shift_started_at is not None:
                    if profile.availability_status == "available":
                        available_agents += 1
                    elif profile.availability_status == "busy":
                        busy_agents += 1

            capacity_total = sum(capacity for _, capacity in valid_members)
            capacity_remaining = sum(
                max(capacity - active_by_profile.get(profile.id, 0), 0)
                for profile, capacity in valid_members
            )
            active_assignments = active_by_queue.get(queue.id, 0)

            metrics.append(
                {
                    "queue_id": queue.id,
                    "queue_name": queue.name,
                    "active_assignments": active_assignments,
                    "unassigned_waiting": waiting_by_queue.get(queue.id, 0),
                    "eligible_agents": len(valid_members),
                    "available_agents": available_agents,
                    "busy_agents": busy_agents,
                    "capacity_total": capacity_total,
                    "capacity_used": active_assignments,
                    "capacity_remaining": capacity_remaining,
                    "average_ticket_age": None,
                    "sla_breach_count": None,
                    "approval_backlog": None,
                }
            )

        return {"queues": metrics}

    async def agent_metrics(self, *, tenant_id: uuid.UUID) -> dict[str, Any]:
        profiles = list(
            (
                await self.session.execute(
                    select(SupportAgentProfile)
                    .join(
                        TenantMembership,
                        (TenantMembership.user_id == SupportAgentProfile.user_id)
                        & (TenantMembership.tenant_id == tenant_id),
                    )
                    .where(SupportAgentProfile.tenant_id == tenant_id)
                    .where(
                        TenantMembership.is_active.is_(True),
                        TenantMembership.role.in_(
                            {
                                TenantMembershipRole.SUPPORT_AGENT,
                                TenantMembershipRole.SUPERVISOR,
                                TenantMembershipRole.ADMINISTRATOR,
                            }
                        ),
                    )
                    .order_by(SupportAgentProfile.created_at)
                )
            )
            .scalars()
            .all()
        )
        profile_ids = [profile.id for profile in profiles]
        active_by_profile = await self._active_assignments_by_profile(profile_ids)
        oldest_by_profile = await self._oldest_assignment_by_profile(profile_ids)
        now = datetime.now(timezone.utc)

        agents: list[dict[str, Any]] = []
        for profile in profiles:
            active = active_by_profile.get(profile.id, 0)
            capacity = self.assignment_service._profile_capacity(profile)
            oldest = oldest_by_profile.get(profile.id)
            oldest_age = None
            if oldest is not None:
                oldest_age = int((now - oldest).total_seconds())

            agents.append(
                {
                    "agent_profile_id": profile.id,
                    "user_id": profile.user_id,
                    "active_assignments": active,
                    "resolved_ticket_count": None,
                    "average_resolution_time": None,
                    "approval_actions": None,
                    "current_capacity": capacity,
                    "remaining_capacity": max(capacity - active, 0),
                    "availability_status": profile.availability_status,
                    "oldest_assignment_age": oldest_age,
                }
            )

        return {"agents": agents}

    def _is_static_capacity_member(
        self,
        *,
        queue: SupportQueue,
        membership: AgentQueueMembership,
        profile: SupportAgentProfile,
        user: User,
        tenant_role: TenantMembershipRole,
    ) -> bool:
        if not queue.is_active or not user.is_active or not profile.is_assignable:
            return False
        if (
            queue.requires_supervisor or queue.name == "supervisor_review"
        ) and tenant_role not in {
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        }:
            return False
        if not self.assignment_service._skill_allowed_for_auto(
            queue.name,
            membership.skill_level,
        ):
            return False
        return True

    async def _active_assignments_by_profile(
        self,
        profile_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, int]:
        if not profile_ids:
            return {}
        rows = (
            await self.session.execute(
                select(
                    TicketAssignment.agent_profile_id,
                    func.count(TicketAssignment.id),
                )
                .where(
                    TicketAssignment.agent_profile_id.in_(profile_ids),
                    TicketAssignment.status == "active",
                )
                .group_by(TicketAssignment.agent_profile_id)
            )
        ).all()
        return {profile_id: int(count) for profile_id, count in rows}

    async def _active_assignments_by_queue(
        self,
        queue_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, int]:
        if not queue_ids:
            return {}
        rows = (
            await self.session.execute(
                select(
                    TicketAssignment.queue_id,
                    func.count(TicketAssignment.id),
                )
                .where(
                    TicketAssignment.queue_id.in_(queue_ids),
                    TicketAssignment.status == "active",
                )
                .group_by(TicketAssignment.queue_id)
            )
        ).all()
        return {queue_id: int(count) for queue_id, count in rows}

    async def _waiting_by_queue(
        self,
        queue_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, int]:
        if not queue_ids:
            return {}
        rows = (
            await self.session.execute(
                select(
                    TicketQueueEntry.queue_id,
                    func.count(TicketQueueEntry.id),
                )
                .where(
                    TicketQueueEntry.queue_id.in_(queue_ids),
                    TicketQueueEntry.status == "waiting",
                )
                .group_by(TicketQueueEntry.queue_id)
            )
        ).all()
        return {queue_id: int(count) for queue_id, count in rows}

    async def _oldest_assignment_by_profile(
        self,
        profile_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, datetime]:
        if not profile_ids:
            return {}
        rows = (
            await self.session.execute(
                select(
                    TicketAssignment.agent_profile_id,
                    func.min(TicketAssignment.assigned_at),
                )
                .where(
                    TicketAssignment.agent_profile_id.in_(profile_ids),
                    TicketAssignment.status == "active",
                )
                .group_by(TicketAssignment.agent_profile_id)
            )
        ).all()
        return {
            profile_id: assigned_at
            for profile_id, assigned_at in rows
            if assigned_at is not None
        }
