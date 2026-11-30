from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.specialties import get_specialty_fallback_chain
from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.agent_run import AgentRun
from app.models.agent_queue_membership import AgentQueueMembership
from app.models.approval_request import ApprovalRequest
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.ticket import Ticket, TicketPriority, TicketStatus
from app.models.ticket_assignment import TicketAssignment
from app.models.ticket_assignment_event import TicketAssignmentEvent
from app.models.ticket_queue_entry import TicketQueueEntry
from app.models.user import User, UserRole
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.models.tenant import TenantMembership, TenantMembershipRole
from app.schemas.assignment import (
    AgentQueueMembershipCreate,
    AgentQueueMembershipRead,
    AssignmentCandidateRead,
    TicketQueueEntryRead,
    AssignmentPreviewRead,
    SupportAgentProfileCreate,
    SupportAgentProfileRead,
    SupportAgentProfileUpdate,
    SupportQueueCreate,
    SupportQueueRead,
    SupportQueueUpdate,
    TicketAssignmentEventRead,
    TicketAssignmentRead,
)
from app.services.notification import NotificationService
from app.services.queue_bootstrap import CANONICAL_ESCALATION_QUEUES
from app.services.ticket_lifecycle import TicketLifecycleService
from app.services.ticket_summary import TicketSummaryService


AVAILABILITY_STATUSES = {"offline", "available", "busy", "away"}
ASSIGNMENT_SOURCES = {
    "manual",
    "automatic",
    "reassignment",
    "supervisor_override",
}
SKILL_LEVELS = {"trainee", "standard", "senior", "specialist"}
SKILL_RANK = {
    "trainee": 1,
    "standard": 2,
    "senior": 3,
    "specialist": 4,
}
RESPONSIBILITY_RANK = {
    "primary": 3,
    "secondary": 2,
    "fallback": 1,
}
AUTOMATIC_ALLOWED_SKILLS = {
    "general_support": {"trainee", "standard", "senior", "specialist"},
    "shipping_support": {"trainee", "standard", "senior", "specialist"},
    "billing_support": {"standard", "senior", "specialist"},
    "refund_review": {"standard", "senior", "specialist"},
    "returns_team": {"standard", "senior", "specialist"},
    "payment_risk": {"standard", "senior", "specialist"},
    "fraud_review": {"senior", "specialist"},
    "supervisor_review": {"standard", "senior", "specialist"},
}
RESTRICTED_SKILL_FIRST_QUEUES = {"fraud_review"}
DEFAULT_CAPACITY = 10
WORKLOAD_WEIGHTS = {
    TicketStatus.WAITING_FOR_CUSTOMER.value: 0.25,
    TicketStatus.ASSIGNED.value: 0.5,
    TicketStatus.IN_PROGRESS.value: 1.0,
    TicketStatus.WAITING_FOR_APPROVAL.value: 0.75,
    TicketStatus.OPEN.value: 0.5,
    TicketStatus.TRIAGED.value: 0.5,
}
PRIORITY_WORKLOAD_BONUS = {
    TicketPriority.LOW.value: 0.0,
    TicketPriority.NORMAL.value: 0.0,
    TicketPriority.HIGH.value: 0.5,
    TicketPriority.URGENT.value: 1.0,
}
SLA_WORKLOAD_BONUS = {
    "healthy": 0.0,
    "warning": 0.5,
    "breached": 1.0,
}
QUEUE_PRIORITY_RANK = {
    TicketPriority.URGENT.value: 0,
    TicketPriority.HIGH.value: 1,
    TicketPriority.NORMAL.value: 2,
    TicketPriority.LOW.value: 3,
}
SLA_RISK_RANK = {
    "breached": 0,
    "warning": 1,
    "healthy": 2,
    "not_tracked": 3,
    None: 3,
}
QUEUE_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
SENSITIVE_METADATA_KEYS = {
    "message",
    "content",
    "customer_message",
    "triggering_message",
    "payment_details",
    "card_number",
    "bank_account",
}


@dataclass(frozen=True)
class AssignmentSelection:
    queue: SupportQueue
    candidates: list[AssignmentCandidateRead]
    selected: AssignmentCandidateRead | None
    recommended_queue: str | None
    metadata: dict[str, Any]
    warnings: list[str]


class AssignmentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_queue(
        self,
        payload: SupportQueueCreate,
        *,
        tenant_id: uuid.UUID,
    ) -> SupportQueue:
        self._validate_queue_name(payload.name)

        queue = SupportQueue(
            tenant_id=tenant_id,
            name=payload.name,
            display_name=payload.display_name,
            description=payload.description,
            is_active=payload.is_active,
            requires_supervisor=payload.requires_supervisor,
            ai_handling_mode=payload.ai_handling_mode,
            max_active_assignments_per_agent=(
                payload.max_active_assignments_per_agent
            ),
        )
        self.session.add(queue)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Support queue conflicts with existing data.",
            ) from exc

        await self.session.refresh(queue)
        return queue

    async def list_queues(
        self,
        *,
        tenant_id: uuid.UUID,
    ) -> list[SupportQueue]:
        result = await self.session.execute(
            select(SupportQueue)
            .where(SupportQueue.tenant_id == tenant_id)
            .order_by(SupportQueue.name)
        )
        return list(result.scalars().all())

    async def get_queue(
        self,
        queue_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> SupportQueue:
        statement = select(SupportQueue).where(SupportQueue.id == queue_id)
        if tenant_id is not None:
            statement = statement.where(SupportQueue.tenant_id == tenant_id)
        queue = (await self.session.execute(statement)).scalar_one_or_none()
        if queue is None:
            raise ResourceNotFoundError("Support queue not found.")
        return queue

    async def get_queue_by_name(
        self,
        name: str,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> SupportQueue | None:
        statement = select(SupportQueue).where(SupportQueue.name == name)
        if tenant_id is not None:
            statement = statement.where(SupportQueue.tenant_id == tenant_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_queue_by_name_for_tenant(
        self,
        name: str,
        tenant_id: uuid.UUID,
    ) -> SupportQueue | None:
        return await self.get_queue_by_name(
            name,
            tenant_id=tenant_id,
        )

    async def update_queue(
        self,
        queue_id: uuid.UUID,
        payload: SupportQueueUpdate,
        *,
        tenant_id: uuid.UUID,
    ) -> SupportQueue:
        queue = await self.get_queue(queue_id, tenant_id=tenant_id)
        fields = payload.model_fields_set

        if "display_name" in fields and payload.display_name is not None:
            queue.display_name = payload.display_name
        if "description" in fields:
            queue.description = payload.description
        if "is_active" in fields and payload.is_active is not None:
            queue.is_active = payload.is_active
        if (
            "requires_supervisor" in fields
            and payload.requires_supervisor is not None
        ):
            queue.requires_supervisor = payload.requires_supervisor
        if "ai_handling_mode" in fields and payload.ai_handling_mode is not None:
            queue.ai_handling_mode = payload.ai_handling_mode
        if "max_active_assignments_per_agent" in fields:
            queue.max_active_assignments_per_agent = (
                payload.max_active_assignments_per_agent
            )

        await self.session.commit()
        await self.session.refresh(queue)
        return queue

    async def create_agent_profile(
        self,
        payload: SupportAgentProfileCreate,
        *,
        tenant_id: uuid.UUID,
    ) -> SupportAgentProfile:
        user = await self.session.get(User, payload.user_id)
        if user is None:
            raise ResourceNotFoundError("User not found.")
        if payload.availability_status not in AVAILABILITY_STATUSES:
            raise BusinessRuleError("Invalid availability status.")
        if payload.is_assignable and not user.is_active:
            raise BusinessRuleError(
                "Inactive users cannot be assignable."
            )
        await self._ensure_user_can_have_agent_profile(
            user_id=payload.user_id,
            tenant_id=tenant_id,
        )

        profile = SupportAgentProfile(
            tenant_id=tenant_id,
            user_id=payload.user_id,
            availability_status=payload.availability_status,
            is_assignable=payload.is_assignable,
            max_active_assignments=payload.max_active_assignments,
            current_shift_started_at=payload.current_shift_started_at,
        )
        self.session.add(profile)

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Support agent profile conflicts with existing data.",
            ) from exc

        return await self.get_agent_profile(profile.id, tenant_id=tenant_id)

    async def update_agent_availability(
        self,
        agent_profile_id: uuid.UUID,
        payload: SupportAgentProfileUpdate,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> SupportAgentProfile:
        profile = await self.get_agent_profile(
            agent_profile_id,
            tenant_id=tenant_id,
        )
        fields = payload.model_fields_set

        if (
            "availability_status" in fields
            and payload.availability_status is not None
        ):
            if payload.availability_status not in AVAILABILITY_STATUSES:
                raise BusinessRuleError("Invalid availability status.")
            profile.availability_status = payload.availability_status
        if "is_assignable" in fields and payload.is_assignable is not None:
            if payload.is_assignable and not profile.user.is_active:
                raise BusinessRuleError(
                    "Inactive users cannot be assignable."
                )
            profile.is_assignable = payload.is_assignable
        if "max_active_assignments" in fields:
            profile.max_active_assignments = payload.max_active_assignments
        if "current_shift_started_at" in fields:
            profile.current_shift_started_at = (
                payload.current_shift_started_at
            )

        await self.session.commit()
        return await self.get_agent_profile(
            agent_profile_id,
            tenant_id=tenant_id,
        )

    async def list_agent_profiles(
        self,
        *,
        tenant_id: uuid.UUID,
    ) -> list[SupportAgentProfile]:
        result = await self.session.execute(
            select(SupportAgentProfile)
            .join(
                TenantMembership,
                (TenantMembership.user_id == SupportAgentProfile.user_id)
                & (TenantMembership.tenant_id == SupportAgentProfile.tenant_id),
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
            .options(
                selectinload(SupportAgentProfile.user),
                selectinload(SupportAgentProfile.memberships).selectinload(
                    AgentQueueMembership.queue
                ),
            )
            .order_by(SupportAgentProfile.created_at)
        )
        return list(result.scalars().all())

    async def get_agent_profile(
        self,
        agent_profile_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> SupportAgentProfile:
        statement = (
            select(SupportAgentProfile)
            .where(SupportAgentProfile.id == agent_profile_id)
            .options(
                selectinload(SupportAgentProfile.user),
                selectinload(SupportAgentProfile.memberships).selectinload(
                    AgentQueueMembership.queue
                ),
            )
        )
        if tenant_id is not None:
            statement = statement.where(SupportAgentProfile.tenant_id == tenant_id)
        result = await self.session.execute(statement)
        profile = result.scalar_one_or_none()
        if profile is None:
            raise ResourceNotFoundError("Support agent profile not found.")
        return profile

    async def get_agent_profile_by_user(
        self,
        user_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> SupportAgentProfile | None:
        statement = (
            select(SupportAgentProfile)
            .where(SupportAgentProfile.user_id == user_id)
            .options(
                selectinload(SupportAgentProfile.user),
                selectinload(SupportAgentProfile.memberships).selectinload(
                    AgentQueueMembership.queue
                ),
            )
        )
        if tenant_id is not None:
            statement = statement.where(SupportAgentProfile.tenant_id == tenant_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def add_agent_to_queue(
        self,
        agent_profile_id: uuid.UUID,
        payload: AgentQueueMembershipCreate,
        *,
        tenant_id: uuid.UUID,
    ) -> AgentQueueMembership:
        profile = await self.get_agent_profile(
            agent_profile_id,
            tenant_id=tenant_id,
        )
        queue = await self.get_queue(payload.queue_id, tenant_id=tenant_id)
        roles = await self.tenant_roles_by_user(
            tenant_id=tenant_id,
            user_ids=[profile.user_id],
        )
        tenant_role = roles.get(profile.user_id)
        if tenant_role is None:
            raise ResourceNotFoundError("Tenant staff membership not found.")
        self._validate_skill_level(payload.skill_level)
        self._validate_membership_restriction(
            profile=profile,
            queue=queue,
            tenant_role=tenant_role,
            skill_level=payload.skill_level,
            responsibility_type=payload.responsibility_type,
        )

        membership = AgentQueueMembership(
            agent_profile_id=agent_profile_id,
            queue_id=payload.queue_id,
            skill_level=payload.skill_level,
            responsibility_type=payload.responsibility_type,
            is_active=payload.is_active,
        )
        self.session.add(membership)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Agent queue membership conflicts with existing data.",
            ) from exc

        await self.session.refresh(membership)
        return membership

    async def remove_agent_from_queue(
        self,
        agent_profile_id: uuid.UUID,
        queue_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> AgentQueueMembership:
        result = await self.session.execute(
            select(AgentQueueMembership)
            .join(AgentQueueMembership.agent_profile)
            .join(AgentQueueMembership.queue)
            .where(
                AgentQueueMembership.agent_profile_id == agent_profile_id,
                AgentQueueMembership.queue_id == queue_id,
                SupportAgentProfile.tenant_id == tenant_id,
                SupportQueue.tenant_id == tenant_id,
            )
        )
        membership = result.scalar_one_or_none()
        if membership is None:
            raise ResourceNotFoundError(
                "Agent queue membership not found."
            )
        membership.is_active = False
        await self.session.commit()
        await self.session.refresh(membership)
        return membership

    async def get_ticket_assignment(
        self,
        ticket_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> TicketAssignment:
        await self._get_ticket(ticket_id, tenant_id=tenant_id)
        assignment = await self._get_active_assignment(
            ticket_id,
            tenant_id=tenant_id,
        )
        if assignment is None:
            raise ResourceNotFoundError("Active ticket assignment not found.")
        return assignment

    async def assign_ticket_manually(
        self,
        *,
        ticket_id: uuid.UUID,
        queue_id: uuid.UUID,
        agent_profile_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        reason: str | None,
        override_membership: bool = False,
        override_capacity: bool = False,
        tenant_id: uuid.UUID | None = None,
    ) -> tuple[TicketAssignment, bool]:
        return await self._assign_ticket(
            ticket_id=ticket_id,
            queue_id=queue_id,
            agent_profile_id=agent_profile_id,
            actor_user_id=actor_user_id,
            reason=reason,
            source="manual",
            override_membership=override_membership,
            override_capacity=override_capacity,
            allow_busy=True,
            event_type="assigned",
            tenant_id=tenant_id,
        )

    async def assign_ticket_automatically(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        explicit_queue_id: uuid.UUID | None,
        reason: str | None,
        tenant_id: uuid.UUID | None = None,
    ) -> tuple[TicketAssignment, bool]:
        selection = await self._select_automatic_agent(
            ticket_id=ticket_id,
            explicit_queue_id=explicit_queue_id,
            tenant_id=tenant_id,
        )
        if selection.selected is None:
            await self._ensure_waiting_queue_entry(
                ticket_id=ticket_id,
                queue=selection.queue,
                actor_user_id=actor_user_id,
                reason=reason or "Queued because no eligible agent is available.",
                selection=selection,
            )
            await self._record_assignment_event(
                ticket_id=ticket_id,
                assignment_id=None,
                event_type="queue_assignment_failed",
                actor_user_id=actor_user_id,
                reason="No eligible agent is available; ticket remains queued.",
                to_queue_id=selection.queue.id,
                metadata_json=selection.metadata,
            )
            await self.session.commit()
            await NotificationService(
                self.session
            ).create_assignment_failure_notification(
                ticket_id=ticket_id,
                queue_id=selection.queue.id,
                reason_code="no_eligible_agent",
                metadata_json=selection.metadata,
            )
            raise ResourceConflictError("No eligible agent is available.")

        if not reason:
            sensitive_txt = " (Sensitive Case)" if selection.metadata.get("sensitive_case") else ""
            req_skill = selection.metadata.get("minimum_skill_level", "standard")
            auto_reason = (
                f"Assigned to {selection.selected.agent_full_name} via {selection.selected.responsibility_type} membership "
                f"in queue '{selection.queue.name}'{sensitive_txt}. "
                f"Agent skill: {selection.selected.skill_level} (Required: {req_skill}). "
                f"Active workload: {selection.selected.active_workload} of {selection.selected.capacity}."
            )
        else:
            auto_reason = reason
        assignment, created = await self._assign_ticket(
            ticket_id=ticket_id,
            queue_id=selection.queue.id,
            agent_profile_id=selection.selected.agent_profile_id,
            actor_user_id=actor_user_id,
            reason=auto_reason,
            source="automatic",
            override_membership=False,
            override_capacity=False,
            allow_busy=False,
            event_type="assigned",
            metadata_json=selection.metadata,
            tenant_id=tenant_id,
        )
        return assignment, created

    async def enqueue_ticket(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        explicit_queue_id: uuid.UUID | None,
        reason: str | None,
        tenant_id: uuid.UUID | None = None,
    ) -> TicketQueueEntry:
        await self._get_ticket(ticket_id, tenant_id=tenant_id)
        if await self._get_active_assignment(ticket_id, tenant_id=tenant_id) is not None:
            raise ResourceConflictError(
                "Assigned tickets cannot also be queued for assignment."
            )
        selection = await self._select_automatic_agent(
            ticket_id=ticket_id,
            explicit_queue_id=explicit_queue_id,
            tenant_id=tenant_id,
        )
        return await self._ensure_waiting_queue_entry(
            ticket_id=ticket_id,
            queue=selection.queue,
            actor_user_id=actor_user_id,
            reason=reason or "Queued for scheduled assignment.",
            selection=selection,
            commit=True,
        )

    async def assign_next_from_queue(
        self,
        *,
        queue_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        reason: str | None,
        tenant_id: uuid.UUID | None = None,
    ) -> tuple[TicketQueueEntry | None, TicketAssignment | None, str | None]:
        queue = await self.get_queue(queue_id, tenant_id=tenant_id)
        while True:
            entry = await self._next_waiting_queue_entry(queue_id)
            if entry is None:
                return None, None, "No waiting tickets in this queue."
            ticket = await self._get_ticket(entry.ticket_id, tenant_id=tenant_id)
            if ticket.status in {TicketStatus.RESOLVED, TicketStatus.CLOSED}:
                await self._cancel_waiting_queue_entries(
                    ticket.id,
                    reason=f"Ticket is {ticket.status.value}; removed from queue.",
                    actor_user_id=actor_user_id,
                )
                await self.session.commit()
                continue
            if await self._get_active_assignment(ticket.id, tenant_id=tenant_id) is not None:
                await self._cancel_waiting_queue_entries(
                    ticket.id,
                    reason="Ticket already has an active assignment.",
                    actor_user_id=actor_user_id,
                )
                await self.session.commit()
                continue
            selection = await self._select_automatic_agent(
                ticket_id=entry.ticket_id,
                explicit_queue_id=queue.id,
                tenant_id=tenant_id,
            )
            break
        if selection.selected is None:
            await self._record_assignment_event(
                ticket_id=entry.ticket_id,
                assignment_id=None,
                event_type="queue_assignment_failed",
                actor_user_id=actor_user_id,
                reason="No eligible agent is available; ticket remains queued.",
                to_queue_id=queue.id,
                metadata_json=selection.metadata,
            )
            await self.session.commit()
            refreshed_entry = await self._get_queue_entry(entry.id)
            return refreshed_entry, None, "No eligible agent is available."

        assignment, _ = await self._assign_ticket(
            ticket_id=entry.ticket_id,
            queue_id=queue.id,
            agent_profile_id=selection.selected.agent_profile_id,
            actor_user_id=actor_user_id,
            reason=reason or entry.scheduling_reason,
            source="automatic",
            override_membership=False,
            override_capacity=False,
            allow_busy=False,
            event_type="assigned",
            metadata_json=selection.metadata,
            tenant_id=tenant_id,
        )
        entry.status = "assigned"
        entry.assigned_at = datetime.now(timezone.utc)
        await self.session.commit()
        refreshed_entry = await self._get_queue_entry(entry.id)
        refreshed_assignment = await self.get_ticket_assignment(
            entry.ticket_id,
            tenant_id=tenant_id,
        )
        return refreshed_entry, refreshed_assignment, None

    async def preview_assignment(
        self,
        *,
        ticket_id: uuid.UUID,
        explicit_queue_id: uuid.UUID | None,
        tenant_id: uuid.UUID | None = None,
    ) -> AssignmentPreviewRead:
        selection = await self._select_automatic_agent(
            ticket_id=ticket_id,
            explicit_queue_id=explicit_queue_id,
            tenant_id=tenant_id,
        )
        active_count = await self._count_active_queue_assignments(
            selection.queue.id
        )
        return AssignmentPreviewRead(
            ticket_id=ticket_id,
            recommended_queue=selection.recommended_queue,
            selected_queue=self.queue_to_read(selection.queue),
            eligible_agents=selection.candidates,
            selected_agent=selection.selected,
            current_workload=active_count,
            capacity=selection.queue.max_active_assignments_per_agent,
            selection_reason=self._selection_reason(selection.queue),
            warnings=selection.warnings,
        )

    async def reassign_ticket(
        self,
        *,
        ticket_id: uuid.UUID,
        queue_id: uuid.UUID,
        agent_profile_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        reason: str | None,
        override_membership: bool = False,
        override_capacity: bool = False,
        tenant_id: uuid.UUID | None = None,
    ) -> TicketAssignment:
        existing = await self._get_active_assignment(ticket_id, tenant_id=tenant_id)
        if existing is None:
            raise ResourceNotFoundError("Active ticket assignment not found.")
        if (
            existing.queue_id == queue_id
            and existing.agent_profile_id == agent_profile_id
        ):
            return existing

        queue = await self.get_queue(queue_id, tenant_id=tenant_id)
        profile = await self.get_agent_profile(
            agent_profile_id,
            tenant_id=tenant_id,
        )
        ticket = await self._get_ticket(ticket_id, tenant_id=tenant_id)
        self._validate_ticket_assignable_lifecycle(ticket)
        await self._validate_assignment_target(
            queue=queue,
            profile=profile,
            source="reassignment",
            override_membership=override_membership,
            override_capacity=override_capacity,
            allow_busy=True,
        )

        now = datetime.now(timezone.utc)
        existing.status = "reassigned"
        existing.unassigned_at = now
        assignment = TicketAssignment(
            ticket_id=ticket_id,
            queue_id=queue_id,
            agent_profile_id=agent_profile_id,
            assigned_by_user_id=actor_user_id,
            assignment_source="reassignment",
            assignment_reason=reason,
            status="active",
        )
        assignment.queue = queue
        assignment.agent_profile = profile
        self.session.add(assignment)
        ticket = await self._get_ticket(ticket_id, tenant_id=tenant_id)
        ticket.assigned_to_id = profile.user_id
        ticket.assignment_method = "reassignment"
        ticket.assigned_at = now
        await self.session.flush()
        await self._record_assignment_event(
            ticket_id=ticket_id,
            assignment_id=assignment.id,
            event_type="reassigned",
            from_queue_id=existing.queue_id,
            to_queue_id=queue_id,
            from_agent_profile_id=existing.agent_profile_id,
            to_agent_profile_id=agent_profile_id,
            actor_user_id=actor_user_id,
            reason=reason,
            metadata_json=await self._build_event_metadata(
                    ticket_id=ticket_id,
                    queue=queue,
                ),
        )
        if override_capacity:
            await self._record_assignment_event(
                ticket_id=ticket_id,
                assignment_id=assignment.id,
                event_type="capacity_override",
                to_queue_id=queue_id,
                to_agent_profile_id=agent_profile_id,
                actor_user_id=actor_user_id,
                reason=reason,
                metadata_json={"capacity_override": True},
            )
        if override_membership:
            await self._record_assignment_event(
                ticket_id=ticket_id,
                assignment_id=assignment.id,
                event_type="supervisor_override",
                to_queue_id=queue_id,
                to_agent_profile_id=agent_profile_id,
                actor_user_id=actor_user_id,
                reason=reason,
                metadata_json={"supervisor_override": True},
            )
        try:
            assignment = await self.get_ticket_assignment(
                ticket_id,
                tenant_id=tenant_id,
            )
            await NotificationService(
                self.session
            ).create_reassignment_notification(
                old_assignment=existing,
                new_assignment=assignment,
                commit=False,
            )
            await TicketLifecycleService(
                self.session
            ).handle_assignment_created(assignment, commit=False)
            await TicketSummaryService(
                self.session
            ).safe_refresh_after_mutation(
                ticket_id,
                reason="assignment_changed",
            )
            if override_capacity:
                await NotificationService(
                    self.session
                ).create_assignment_notification(
                    assignment=assignment,
                    notification_type="capacity_override",
                    priority="high",
                    source_event_type="capacity_override",
                    commit=False,
                )
            await self._commit_assignment()
        except Exception:
            await self.session.rollback()
            raise
        assignment = await self.get_ticket_assignment(ticket_id, tenant_id=tenant_id)
        return assignment

    async def unassign_ticket(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        reason: str | None,
        tenant_id: uuid.UUID | None = None,
    ) -> TicketAssignment:
        assignment = await self._get_active_assignment(ticket_id, tenant_id=tenant_id)
        if assignment is None:
            raise ResourceNotFoundError("Active ticket assignment not found.")

        assignment.status = "released"
        assignment.unassigned_at = datetime.now(timezone.utc)
        ticket = await self._get_ticket(ticket_id, tenant_id=tenant_id)
        ticket.assigned_to_id = None
        ticket.assignment_method = None
        ticket.assigned_at = None
        await self._record_assignment_event(
            ticket_id=ticket_id,
            assignment_id=assignment.id,
            event_type="unassigned",
            from_queue_id=assignment.queue_id,
            from_agent_profile_id=assignment.agent_profile_id,
            actor_user_id=actor_user_id,
            reason=reason,
            metadata_json={},
        )
        await self.session.flush()
        try:
            await NotificationService(
                self.session
            ).create_unassignment_notification(
                assignment=assignment,
                commit=False,
            )
            await TicketLifecycleService(
                self.session
            ).handle_assignment_released(assignment, commit=False)
            await TicketSummaryService(
                self.session
            ).safe_refresh_after_mutation(
                ticket_id,
                reason="assignment_released",
            )
            await self._commit_assignment()
        except Exception:
            await self.session.rollback()
            raise
        return assignment

    async def list_assignment_history(
        self,
        ticket_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> list[TicketAssignmentEvent]:
        await self._get_ticket(ticket_id, tenant_id=tenant_id)
        result = await self.session.execute(
            select(TicketAssignmentEvent)
            .where(TicketAssignmentEvent.ticket_id == ticket_id)
            .order_by(TicketAssignmentEvent.created_at)
        )
        return list(result.scalars().all())

    async def record_assignment_failure(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        reason: str,
        metadata_json: dict[str, Any] | None = None,
        tenant_id: uuid.UUID | None = None,
    ) -> TicketAssignmentEvent:
        await self._get_ticket(ticket_id, tenant_id=tenant_id)
        event = await self._record_assignment_event(
            ticket_id=ticket_id,
            assignment_id=None,
            event_type="automatic_assignment_failed",
            actor_user_id=actor_user_id,
            reason=reason,
            metadata_json=metadata_json or {},
        )
        await self.session.commit()
        return event

    async def list_queue_workload(
        self,
        queue_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        queue = await self.get_queue(queue_id, tenant_id=tenant_id)
        active_count = await self._count_active_queue_assignments(queue_id)
        available_count = await self._count_queue_agents(
            queue_id=queue_id,
            availability_status="available",
        )
        busy_count = await self._count_queue_agents(
            queue_id=queue_id,
            availability_status="busy",
        )
        capacity_total = await self._queue_capacity_total(queue)
        waiting_count = await self._count_waiting_queue_entries(queue_id)
        return {
            "queue": self.queue_to_read(queue),
            "active_assignment_count": active_count,
            "unassigned_waiting_count": waiting_count,
            "available_agent_count": available_count,
            "busy_agent_count": busy_count,
            "capacity_total": capacity_total,
            "capacity_used": active_count,
            "capacity_remaining": max(capacity_total - active_count, 0),
        }

    async def list_agent_workload(
        self,
        agent_profile_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        profile = await self.get_agent_profile(
            agent_profile_id,
            tenant_id=tenant_id,
        )
        active_count = await self._count_active_agent_assignments(
            agent_profile_id
        )
        capacity = self._profile_capacity(profile)
        oldest_age = await self._oldest_assignment_age_seconds(
            agent_profile_id
        )
        profile_read = await self.profile_to_read(profile)
        return {
            "agent": profile_read,
            "active_assignments": active_count,
            "capacity": capacity,
            "remaining_capacity": max(capacity - active_count, 0),
            "availability": profile.availability_status,
            "queue_memberships": profile_read.queue_memberships,
            "oldest_assigned_ticket_age_seconds": oldest_age,
        }

    async def _assign_ticket(
        self,
        *,
        ticket_id: uuid.UUID,
        queue_id: uuid.UUID,
        agent_profile_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        reason: str | None,
        source: str,
        override_membership: bool,
        override_capacity: bool,
        allow_busy: bool,
        event_type: str,
        metadata_json: dict[str, Any] | None = None,
        tenant_id: uuid.UUID | None = None,
    ) -> tuple[TicketAssignment, bool]:
        self._validate_assignment_source(source)
        queue = await self.get_queue(queue_id, tenant_id=tenant_id)
        profile = await self.get_agent_profile(
            agent_profile_id,
            tenant_id=tenant_id,
        )
        ticket = await self._get_ticket(ticket_id, tenant_id=tenant_id)
        if profile.tenant_id != queue.tenant_id or ticket.tenant_id != queue.tenant_id:
            raise ResourceNotFoundError("Assignment target not found.")
        self._validate_ticket_assignable_lifecycle(ticket)
        existing = await self._get_active_assignment(ticket_id, tenant_id=tenant_id)
        if existing is not None:
            if (
                existing.queue_id == queue_id
                and existing.agent_profile_id == agent_profile_id
            ):
                return existing, False
            raise ResourceConflictError(
                "Ticket already has an active conflicting assignment."
            )

        await self._validate_assignment_target(
            queue=queue,
            profile=profile,
            source=source,
            override_membership=override_membership,
            override_capacity=override_capacity,
            allow_busy=allow_busy,
        )

        assignment_source = (
            "supervisor_override"
            if override_membership or override_capacity
            else source
        )
        assignment = TicketAssignment(
            ticket_id=ticket_id,
            queue_id=queue_id,
            agent_profile_id=agent_profile_id,
            assigned_by_user_id=actor_user_id,
            assignment_source=assignment_source,
            assignment_reason=reason,
            status="active",
        )
        assignment.queue = queue
        assignment.agent_profile = profile
        self.session.add(assignment)
        ticket.assigned_to_id = profile.user_id
        ticket.assignment_method = assignment_source
        ticket.assigned_at = datetime.now(timezone.utc)
        await self.session.flush()

        from app.models.conversation import Conversation
        conversation = await self.session.scalar(
            select(Conversation).where(Conversation.ticket_id == ticket_id)
        )
        if conversation:
            from app.services.conversation_runtime import (
                ConversationRuntimeService,
            )

            await ConversationRuntimeService(
                self.session,
            ).assign_to_human(
                conversation_id=conversation.id,
                tenant_id=ticket.tenant_id,
                owner_user_id=profile.user_id,
                record_timeline=False,
                commit=False,
            )
            self.session.add(
                Message(
                    conversation_id=conversation.id,
                    sender_id=None,
                    sender_type=MessageSenderType.SYSTEM,
                    visibility=MessageVisibility.CUSTOMER_VISIBLE,
                    content=(
                        f"{profile.user.full_name.split(' ')[0]} "
                        "joined the conversation."
                    ),
                    model_generated=False,
                    message_metadata={
                        "operation": "assignment_joined_notice",
                        "assignment_source": assignment_source,
                    },
                )
            )
            await self.session.flush()

        event_metadata = metadata_json or await self._build_event_metadata(
            ticket_id=ticket_id,
            queue=queue,
        )
        await self._record_assignment_event(
            ticket_id=ticket_id,
            assignment_id=assignment.id,
            event_type=event_type,
            to_queue_id=queue_id,
            to_agent_profile_id=agent_profile_id,
            actor_user_id=actor_user_id,
            reason=reason,
            metadata_json=event_metadata,
        )
        await self._close_waiting_queue_entry(ticket_id)
        if override_capacity:
            await self._record_assignment_event(
                ticket_id=ticket_id,
                assignment_id=assignment.id,
                event_type="capacity_override",
                to_queue_id=queue_id,
                to_agent_profile_id=agent_profile_id,
                actor_user_id=actor_user_id,
                reason=reason,
                metadata_json={"capacity_override": True},
            )
        if override_membership:
            await self._record_assignment_event(
                ticket_id=ticket_id,
                assignment_id=assignment.id,
                event_type="supervisor_override",
                to_queue_id=queue_id,
                to_agent_profile_id=agent_profile_id,
                actor_user_id=actor_user_id,
                reason=reason,
                metadata_json={"supervisor_override": True},
            )

        try:
            await NotificationService(
                self.session
            ).create_assignment_notification(
                assignment=assignment,
                priority="high" if override_capacity else "normal",
                notification_type=(
                    "capacity_override"
                    if override_capacity
                    else "ticket_assigned"
                ),
                source_event_type=(
                    "capacity_override"
                    if override_capacity
                    else event_type
                ),
                commit=False,
            )
            await TicketLifecycleService(
                self.session
            ).handle_assignment_created(assignment, commit=False)
            await TicketSummaryService(
                self.session
            ).safe_refresh_after_mutation(
                ticket_id,
                reason="assignment_created",
            )
            await self._commit_assignment()
        except Exception:
            await self.session.rollback()
            raise
        assignment = await self.get_ticket_assignment(ticket_id, tenant_id=tenant_id)
        return assignment, True

    async def _validate_assignment_target(
        self,
        *,
        queue: SupportQueue,
        profile: SupportAgentProfile,
        source: str,
        override_membership: bool,
        override_capacity: bool,
        allow_busy: bool,
    ) -> None:
        if profile.tenant_id != queue.tenant_id:
            raise ResourceNotFoundError("Assignment target not found.")
        if not queue.is_active:
            raise ResourceConflictError("Support queue is inactive.")
        if not profile.user.is_active:
            raise ResourceConflictError("Agent user is inactive.")
        if not profile.is_assignable:
            raise ResourceConflictError("Agent is not assignable.")
        if profile.availability_status in {"offline", "away"}:
            raise ResourceConflictError("Agent is unavailable.")
        if profile.availability_status == "busy" and not allow_busy:
            raise ResourceConflictError("Agent is busy.")
        roles = await self.tenant_roles_by_user(
            tenant_id=queue.tenant_id,
            user_ids=[profile.user_id],
        )
        tenant_role = roles.get(profile.user_id)
        if tenant_role is None:
            raise ResourceConflictError("Agent tenant membership is inactive.")
        if (
            queue.requires_supervisor
            or queue.name == "supervisor_review"
        ) and tenant_role not in {
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        }:
            raise ResourceConflictError(
                "Queue requires a supervisor or administrator."
            )

        membership = self._active_membership(profile, queue.id)
        if membership is None and not override_membership:
            raise ResourceConflictError(
                "Agent is not an active member of the support queue."
            )
        if membership is not None:
            self._validate_membership_restriction(
                profile=profile,
                queue=queue,
                tenant_role=tenant_role,
                skill_level=membership.skill_level,
                responsibility_type=membership.responsibility_type,
                enforce_capacity_limit=False,
            )
        if source == "automatic":
            if membership is None:
                raise ResourceConflictError(
                    "Automatic assignment requires queue membership."
                )
            if not self._skill_allowed_for_auto(
                queue.name,
                membership.skill_level,
            ):
                raise ResourceConflictError(
                    "Agent skill level is not eligible for automatic "
                    "assignment to this queue."
                )

        workload = await self._count_active_agent_assignments(profile.id)
        capacity = self._effective_capacity(profile, queue)
        if workload >= capacity and not override_capacity:
            raise ResourceConflictError("Agent assignment capacity exceeded.")

    async def _ensure_user_can_have_agent_profile(
        self,
        *,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> None:
        result = await self.session.execute(
            select(TenantMembership).where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.user_id == user_id,
                TenantMembership.is_active.is_(True),
                TenantMembership.role.in_(
                    {
                        TenantMembershipRole.SUPPORT_AGENT,
                        TenantMembershipRole.SUPERVISOR,
                        TenantMembershipRole.ADMINISTRATOR,
                    }
                ),
            )
        )
        if result.scalar_one_or_none() is None:
            raise ResourceNotFoundError("Tenant staff membership not found.")

    async def tenant_roles_by_user(
        self,
        *,
        tenant_id: uuid.UUID,
        user_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, TenantMembershipRole]:
        if not user_ids:
            return {}
        result = await self.session.execute(
            select(TenantMembership.user_id, TenantMembership.role).where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.user_id.in_(user_ids),
                TenantMembership.is_active.is_(True),
            )
        )
        return {user_id: role for user_id, role in result.all()}

    @staticmethod
    def _validate_ticket_assignable_lifecycle(ticket: Ticket) -> None:
        if ticket.status in {TicketStatus.RESOLVED, TicketStatus.CLOSED}:
            raise ResourceConflictError(
                "Resolved or closed tickets must be reopened before "
                "assignment."
            )

    async def _select_automatic_agent(
        self,
        *,
        ticket_id: uuid.UUID,
        explicit_queue_id: uuid.UUID | None,
        tenant_id: uuid.UUID | None = None,
    ) -> AssignmentSelection:
        ticket = await self._get_ticket(ticket_id, tenant_id=tenant_id)
        effective_tenant_id = tenant_id or ticket.tenant_id
        metadata = await self._latest_escalation_metadata(ticket.id)
        recommended_queue = self._metadata_queue(metadata)
        requires_handoff = metadata.get("requires_human_handoff")
        warnings: list[str] = []

        if explicit_queue_id is None:
            if not metadata:
                raise BusinessRuleError(
                    "Automatic assignment requires escalation metadata "
                    "or an explicit queue."
                )
            if requires_handoff is False:
                raise ResourceConflictError(
                    "No-handoff escalation cannot be auto-assigned."
                )
            if recommended_queue is None:
                raise BusinessRuleError(
                    "Escalation metadata does not include a queue."
                )
            
            queue_names_to_try = get_specialty_fallback_chain(recommended_queue)
            
            queue = None
            candidates: list[AssignmentCandidateRead] = []
            
            for q_name in queue_names_to_try:
                candidate_queue = await self.get_queue_by_name(
                    q_name,
                    tenant_id=effective_tenant_id,
                )
                if not candidate_queue or not candidate_queue.is_active:
                    continue
                
                if metadata.get("requires_supervisor") and not (
                    candidate_queue.requires_supervisor or candidate_queue.name == "supervisor_review"
                ):
                    continue
                
                candidates = await self._eligible_candidates(candidate_queue, metadata)
                if candidates:
                    queue = candidate_queue
                    break
                    
            if not queue:
                # Fallback to the first recommended queue if all fallbacks are empty, 
                # just to have a queue target for the failure notification.
                queue = await self.get_queue_by_name(
                    queue_names_to_try[0],
                    tenant_id=effective_tenant_id,
                )
                if not queue:
                    raise ResourceNotFoundError("Recommended queue not found.")

        else:
            queue = await self.get_queue(
                explicit_queue_id,
                tenant_id=effective_tenant_id,
            )
            if recommended_queue and recommended_queue != queue.name:
                warnings.append("Explicit queue overrides recommendation.")
            
            if not queue.is_active:
                raise ResourceConflictError("Support queue is inactive.")
            if metadata.get("requires_supervisor") and not (
                queue.requires_supervisor or queue.name == "supervisor_review"
            ):
                warnings.append(
                    "Supervisor escalation requires a supervisor-compatible "
                    "queue."
                )
            candidates = await self._eligible_candidates(queue, metadata)

        return AssignmentSelection(
            queue=queue,
            candidates=candidates,
            selected=candidates[0] if candidates else None,
            recommended_queue=recommended_queue,
            metadata=self._sanitize_metadata(
                {
                    **metadata,
                    "recommended_queue": recommended_queue,
                    "actual_queue": queue.name,
                    "matched_recommendation": (
                        recommended_queue is None
                        or recommended_queue == queue.name
                    ),
                    "ticket_priority": ticket.priority.value,
                    "active_workload_before": (
                        candidates[0].active_workload
                        if candidates
                        else None
                    ),
                    "weighted_workload_before": (
                        candidates[0].weighted_workload
                        if candidates
                        else None
                    ),
                    "capacity": (
                        candidates[0].capacity
                        if candidates
                        else None
                    ),
                    "required_support_role": self._required_role_for_queue(queue),
                    "candidate_count": len(candidates),
                    "candidate_exclusion_summary": (
                        await self._candidate_exclusion_summary(queue, metadata)
                    ),
                    "selected_agent_profile_id": (
                        str(candidates[0].agent_profile_id)
                        if candidates
                        else None
                    ),
                    "remaining_capacity": (
                        candidates[0].remaining_capacity
                        if candidates
                        else None
                    ),
                    "scheduling_reason": self._queue_scheduling_reason(ticket),
                    "assignment_method": "automatic",
                    "reason_code": (
                        "ASSIGNMENT_CANDIDATE_SELECTED"
                        if candidates
                        else "NO_ELIGIBLE_AGENT"
                    ),
                }
            ),
            warnings=warnings,
        )

    async def _ensure_waiting_queue_entry(
        self,
        *,
        ticket_id: uuid.UUID,
        queue: SupportQueue,
        actor_user_id: uuid.UUID,
        reason: str,
        selection: AssignmentSelection,
        commit: bool = False,
    ) -> TicketQueueEntry:
        ticket = await self._get_ticket(ticket_id)
        if await self._get_active_assignment(ticket_id) is not None:
            raise ResourceConflictError(
                "Assigned tickets cannot also be queued for assignment."
            )
        existing_result = await self.session.execute(
            select(TicketQueueEntry).where(
                TicketQueueEntry.ticket_id == ticket_id,
                TicketQueueEntry.status == "waiting",
            )
        )
        existing = existing_result.scalar_one_or_none()
        if existing is not None:
            if existing.queue_id != queue.id:
                existing.status = "cancelled"
                existing = None
            else:
                return existing

        metadata = self._sanitize_metadata(
            {
                **selection.metadata,
                "selected_queue": queue.name,
                "required_support_role": self._required_role_for_queue(queue),
                "reason_code": "NO_ELIGIBLE_AGENT",
            }
        )
        entry = TicketQueueEntry(
            ticket_id=ticket_id,
            queue_id=queue.id,
            required_support_role=self._required_role_for_queue(queue),
            priority_rank=QUEUE_PRIORITY_RANK[ticket.priority.value],
            sla_risk_rank=SLA_RISK_RANK[self._ticket_sla_risk(ticket)],
            scheduling_reason=reason,
            assignment_method="automatic_queue",
            metadata_json=metadata,
        )
        entry.queue = queue
        self.session.add(entry)
        ticket.required_support_role = entry.required_support_role
        ticket.assignment_method = "queued"
        await self.session.flush()
        await self._record_assignment_event(
            ticket_id=ticket_id,
            assignment_id=None,
            event_type="queue_enqueued",
            actor_user_id=actor_user_id,
            reason=reason,
            to_queue_id=queue.id,
            metadata_json=metadata,
        )
        if commit:
            await self.session.commit()
        return entry

    async def _next_waiting_queue_entry(
        self,
        queue_id: uuid.UUID,
    ) -> TicketQueueEntry | None:
        result = await self.session.execute(
            select(TicketQueueEntry)
            .where(
                TicketQueueEntry.queue_id == queue_id,
                TicketQueueEntry.status == "waiting",
            )
            .options(selectinload(TicketQueueEntry.queue))
            .order_by(
                TicketQueueEntry.priority_rank.asc(),
                TicketQueueEntry.sla_risk_rank.asc(),
                TicketQueueEntry.entered_at.asc(),
                TicketQueueEntry.ticket_id.asc(),
            )
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _get_queue_entry(
        self,
        entry_id: uuid.UUID,
    ) -> TicketQueueEntry:
        result = await self.session.execute(
            select(TicketQueueEntry)
            .where(TicketQueueEntry.id == entry_id)
            .options(selectinload(TicketQueueEntry.queue))
        )
        entry = result.scalar_one_or_none()
        if entry is None:
            raise ResourceNotFoundError("Ticket queue entry not found.")
        return entry

    async def _close_waiting_queue_entry(self, ticket_id: uuid.UUID) -> None:
        result = await self.session.execute(
            select(TicketQueueEntry).where(
                TicketQueueEntry.ticket_id == ticket_id,
                TicketQueueEntry.status == "waiting",
            )
        )
        for entry in result.scalars().all():
            entry.status = "assigned"
            entry.assigned_at = datetime.now(timezone.utc)

    async def cancel_waiting_queue_entries_for_lifecycle(
        self,
        ticket_id: uuid.UUID,
        *,
        reason: str,
        actor_user_id: uuid.UUID | None,
    ) -> None:
        await self._cancel_waiting_queue_entries(
            ticket_id,
            reason=reason,
            actor_user_id=actor_user_id,
        )

    async def _cancel_waiting_queue_entries(
        self,
        ticket_id: uuid.UUID,
        *,
        reason: str,
        actor_user_id: uuid.UUID | None,
    ) -> None:
        result = await self.session.execute(
            select(TicketQueueEntry).where(
                TicketQueueEntry.ticket_id == ticket_id,
                TicketQueueEntry.status == "waiting",
            )
        )
        for entry in result.scalars().all():
            entry.status = "cancelled"
            entry.metadata_json = self._sanitize_metadata(
                {
                    **(entry.metadata_json or {}),
                    "cancelled_reason": reason,
                }
            )
            await self._record_assignment_event(
                ticket_id=ticket_id,
                assignment_id=None,
                event_type="queue_assignment_failed",
                actor_user_id=actor_user_id,
                reason=reason,
                from_queue_id=entry.queue_id,
                metadata_json={
                    "reason_code": "QUEUE_ENTRY_CANCELLED",
                    "cancelled_reason": reason,
                },
            )

    def _ticket_sla_risk_from_values(
        self,
        *,
        created_at: datetime | None,
        sla_due_at: datetime | None,
    ) -> str | None:
        if sla_due_at is None:
            return "not_tracked"
        now = datetime.now(timezone.utc)
        due_at = sla_due_at
        if due_at.tzinfo is None:
            due_at = due_at.replace(tzinfo=timezone.utc)
        created = created_at or now
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if now >= due_at:
            return "breached"
        total_seconds = max((due_at - created).total_seconds(), 1)
        elapsed_seconds = max((now - created).total_seconds(), 0)
        return "warning" if elapsed_seconds / total_seconds >= 0.75 else "healthy"

    @staticmethod
    def _required_role_for_queue(queue: SupportQueue) -> str:
        if queue.requires_supervisor or queue.name == "supervisor_review":
            return UserRole.SUPERVISOR.value
        return UserRole.SUPPORT_AGENT.value

    def _ticket_sla_risk(self, ticket: Ticket) -> str | None:
        return self._ticket_sla_risk_from_values(
            created_at=ticket.created_at,
            sla_due_at=ticket.sla_due_at,
        )

    def _queue_scheduling_reason(self, ticket: Ticket) -> str:
        return (
            f"{ticket.priority.value} priority; "
            f"SLA risk {self._ticket_sla_risk(ticket) or 'not_tracked'}; "
            "ordered by priority, SLA risk, waiting age, queue entry time, ticket id"
        )

    async def _eligible_candidates(
        self,
        queue: SupportQueue,
        metadata: dict[str, Any] | None = None,
    ) -> list[AssignmentCandidateRead]:
        statement = (
            select(AgentQueueMembership)
            .join(AgentQueueMembership.agent_profile)
            .join(SupportAgentProfile.user)
            .where(
                AgentQueueMembership.queue_id == queue.id,
                AgentQueueMembership.is_active.is_(True),
                SupportAgentProfile.tenant_id == queue.tenant_id,
                SupportAgentProfile.is_assignable.is_(True),
                SupportAgentProfile.availability_status == "available",
                User.is_active.is_(True),
                SupportAgentProfile.current_shift_started_at.isnot(None),
            )
            .options(
                selectinload(AgentQueueMembership.agent_profile).selectinload(
                    SupportAgentProfile.user
                )
            )
        )
        result = await self.session.execute(statement)
        memberships = list(result.scalars().all())
        roles = await self.tenant_roles_by_user(
            tenant_id=queue.tenant_id,
            user_ids=[item.agent_profile.user_id for item in memberships],
        )
        candidates: list[AssignmentCandidateRead] = []

        for membership in memberships:
            profile = membership.agent_profile
            tenant_role = roles.get(profile.user_id)
            if tenant_role is None:
                continue
            if queue.name == "supervisor_review" and (
                tenant_role
                not in {
                    TenantMembershipRole.SUPERVISOR,
                    TenantMembershipRole.ADMINISTRATOR,
                }
            ):
                continue
            if queue.requires_supervisor and (
                tenant_role
                not in {
                    TenantMembershipRole.SUPERVISOR,
                    TenantMembershipRole.ADMINISTRATOR,
                }
            ):
                continue
            if not self._skill_allowed_for_auto(
                queue.name,
                membership.skill_level,
            ):
                continue
                
            # Filter by metadata requirements
            if metadata:
                min_skill = metadata.get("minimum_skill_level")
                if min_skill and SKILL_RANK.get(membership.skill_level, 0) < SKILL_RANK.get(min_skill, 0):
                    continue
                    
                if metadata.get("certification_required") and membership.skill_level != "specialist":
                    continue
                    
                if metadata.get("sensitive_case") and membership.responsibility_type == "fallback":
                    continue
                    
            active_workload = await self._count_active_agent_assignments(profile.id)
            weighted_workload = await self._weighted_agent_workload(profile.id)
            capacity = self._effective_capacity(profile, queue)
            if weighted_workload >= capacity:
                continue
            last_assigned_at = await self._last_assigned_at(profile.id)
            recent_assignment_count = await self._recent_assignment_count(profile.id)
            candidates.append(
                AssignmentCandidateRead(
                    agent_profile_id=profile.id,
                    agent_user_id=profile.user_id,
                    agent_full_name=profile.user.full_name,
                    user_role=tenant_role.value,
                    skill_level=membership.skill_level,
                    responsibility_type=membership.responsibility_type,
                    active_workload=active_workload,
                    weighted_workload=round(weighted_workload, 2),
                    capacity=capacity,
                    remaining_capacity=max(int(capacity - weighted_workload), 0),
                    last_assigned_at=last_assigned_at,
                    recent_assignment_count=recent_assignment_count,
                )
            )

        if queue.name in RESTRICTED_SKILL_FIRST_QUEUES:
            return sorted(
                candidates,
                key=lambda candidate: (
                    -RESPONSIBILITY_RANK.get(candidate.responsibility_type, 1),
                    -SKILL_RANK[candidate.skill_level],
                    candidate.weighted_workload,
                    candidate.recent_assignment_count,
                    candidate.last_assigned_at or datetime.min.replace(tzinfo=timezone.utc),
                    -candidate.remaining_capacity,
                    str(candidate.agent_profile_id),
                ),
            )

        return sorted(
            candidates,
            key=lambda candidate: (
                -RESPONSIBILITY_RANK.get(candidate.responsibility_type, 1),
                candidate.weighted_workload,
                candidate.recent_assignment_count,
                candidate.last_assigned_at or datetime.min.replace(tzinfo=timezone.utc),
                -SKILL_RANK[candidate.skill_level],
                -candidate.remaining_capacity,
                str(candidate.agent_profile_id),
            ),
        )

    async def _latest_escalation_metadata(
        self,
        ticket_id: uuid.UUID,
    ) -> dict[str, Any]:
        run_result = await self.session.execute(
            select(AgentRun)
            .where(AgentRun.ticket_id == ticket_id)
            .order_by(AgentRun.created_at.desc())
            .limit(1)
        )
        run = run_result.scalar_one_or_none()
        if run is None:
            return {}

        approval_result = await self.session.execute(
            select(ApprovalRequest)
            .where(ApprovalRequest.agent_run_id == run.id)
            .order_by(ApprovalRequest.created_at.desc())
            .limit(1)
        )
        approval = approval_result.scalar_one_or_none()
        metadata: dict[str, Any] = {}
        if approval is not None and approval.approval_metadata:
            metadata.update(approval.approval_metadata)
        if run.state_json:
            for key in (
                "escalation_queue",
                "escalation_handoff_type",
                "escalation_priority",
                "requires_human_handoff",
                "requires_supervisor",
                "sla_minutes",
                "sla_due_at",
            ):
                if key not in metadata and key in run.state_json:
                    metadata[key] = run.state_json[key]
        return self._sanitize_metadata(metadata)

    async def _build_event_metadata(
        self,
        *,
        ticket_id: uuid.UUID,
        queue: SupportQueue,
    ) -> dict[str, Any]:
        ticket = await self._get_ticket(ticket_id)
        metadata = await self._latest_escalation_metadata(ticket_id)
        recommended_queue = self._metadata_queue(metadata)
        return self._sanitize_metadata(
            {
                **metadata,
                "recommended_queue": recommended_queue,
                "actual_queue": queue.name,
                "matched_recommendation": (
                    recommended_queue is None
                    or recommended_queue == queue.name
                ),
                "handoff_type": metadata.get("escalation_handoff_type"),
                "requires_supervisor": metadata.get("requires_supervisor"),
                "ticket_priority": ticket.priority.value,
            }
        )

    async def _record_assignment_event(
        self,
        *,
        ticket_id: uuid.UUID,
        assignment_id: uuid.UUID | None,
        event_type: str,
        actor_user_id: uuid.UUID | None,
        reason: str | None,
        metadata_json: dict[str, Any],
        from_queue_id: uuid.UUID | None = None,
        to_queue_id: uuid.UUID | None = None,
        from_agent_profile_id: uuid.UUID | None = None,
        to_agent_profile_id: uuid.UUID | None = None,
    ) -> TicketAssignmentEvent:
        event = TicketAssignmentEvent(
            ticket_id=ticket_id,
            assignment_id=assignment_id,
            event_type=event_type,
            from_queue_id=from_queue_id,
            to_queue_id=to_queue_id,
            from_agent_profile_id=from_agent_profile_id,
            to_agent_profile_id=to_agent_profile_id,
            actor_user_id=actor_user_id,
            reason=reason,
            metadata_json=self._sanitize_metadata(metadata_json),
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def _commit_assignment(self) -> None:
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Ticket assignment conflicts with existing data."
            ) from exc

    async def _get_ticket(
        self,
        ticket_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> Ticket:
        statement = select(Ticket).where(Ticket.id == ticket_id)
        if tenant_id is not None:
            statement = statement.where(Ticket.tenant_id == tenant_id)
        result = await self.session.execute(
            statement.execution_options(populate_existing=True)
        )
        ticket = result.scalar_one_or_none()
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")
        return ticket

    async def _get_active_assignment(
        self,
        ticket_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> TicketAssignment | None:
        statement = (
            select(TicketAssignment)
            .join(Ticket, Ticket.id == TicketAssignment.ticket_id)
            .where(
                TicketAssignment.ticket_id == ticket_id,
                TicketAssignment.status == "active",
            )
            .options(
                selectinload(TicketAssignment.queue),
                selectinload(TicketAssignment.agent_profile).selectinload(
                    SupportAgentProfile.user
                ),
            )
        )
        if tenant_id is not None:
            statement = statement.where(Ticket.tenant_id == tenant_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def _count_active_agent_assignments(
        self,
        agent_profile_id: uuid.UUID,
    ) -> int:
        result = await self.session.execute(
            select(func.count(TicketAssignment.id)).where(
                TicketAssignment.agent_profile_id == agent_profile_id,
                TicketAssignment.status == "active",
            )
        )
        return int(result.scalar_one())

    async def _weighted_agent_workload(
        self,
        agent_profile_id: uuid.UUID,
    ) -> float:
        result = await self.session.execute(
            select(Ticket.status, Ticket.priority, Ticket.created_at, Ticket.sla_due_at)
            .join(TicketAssignment, TicketAssignment.ticket_id == Ticket.id)
            .where(
                TicketAssignment.agent_profile_id == agent_profile_id,
                TicketAssignment.status == "active",
            )
        )
        workload = 0.0
        for status, priority, created_at, sla_due_at in result.all():
            status_value = getattr(status, "value", str(status))
            priority_value = getattr(priority, "value", str(priority))
            workload += WORKLOAD_WEIGHTS.get(status_value, 1.0)
            workload += PRIORITY_WORKLOAD_BONUS.get(priority_value, 0.0)
            if sla_due_at is not None:
                risk = self._ticket_sla_risk_from_values(
                    created_at=created_at,
                    sla_due_at=sla_due_at,
                )
                workload += SLA_WORKLOAD_BONUS.get(risk, 0.0)
        return workload

    async def _last_assigned_at(
        self,
        agent_profile_id: uuid.UUID,
    ) -> datetime | None:
        result = await self.session.execute(
            select(func.max(TicketAssignment.assigned_at)).where(
                TicketAssignment.agent_profile_id == agent_profile_id,
            )
        )
        return result.scalar_one_or_none()

    async def _recent_assignment_count(
        self,
        agent_profile_id: uuid.UUID,
    ) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        result = await self.session.execute(
            select(func.count(TicketAssignment.id)).where(
                TicketAssignment.agent_profile_id == agent_profile_id,
                TicketAssignment.assigned_at >= cutoff,
            )
        )
        return int(result.scalar_one())

    async def _count_waiting_queue_entries(self, queue_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(func.count(TicketQueueEntry.id)).where(
                TicketQueueEntry.queue_id == queue_id,
                TicketQueueEntry.status == "waiting",
            )
        )
        return int(result.scalar_one())

    async def _candidate_exclusion_summary(
        self,
        queue: SupportQueue,
        metadata: dict[str, Any] | None,
    ) -> dict[str, int]:
        summary = {
            "NO_ACTIVE_MEMBERSHIP": 0,
            "NO_AVAILABLE_AGENT": 0,
            "NO_ACTIVE_SHIFT": 0,
            "NO_CAPACITY": 0,
            "SKILL_MISMATCH": 0,
            "ROLE_MISMATCH": 0,
        }
        result = await self.session.execute(
            select(AgentQueueMembership)
            .join(AgentQueueMembership.agent_profile)
            .join(SupportAgentProfile.user)
            .where(AgentQueueMembership.queue_id == queue.id)
            .options(
                selectinload(AgentQueueMembership.agent_profile).selectinload(
                    SupportAgentProfile.user
                )
            )
        )
        memberships = list(result.scalars().all())
        roles = await self.tenant_roles_by_user(
            tenant_id=queue.tenant_id,
            user_ids=[item.agent_profile.user_id for item in memberships],
        )
        for membership in memberships:
            profile = membership.agent_profile
            tenant_role = roles.get(profile.user_id)
            if not membership.is_active or tenant_role is None:
                summary["NO_ACTIVE_MEMBERSHIP"] += 1
            elif not profile.is_assignable or not profile.user.is_active:
                summary["NO_AVAILABLE_AGENT"] += 1
            elif profile.availability_status != "available":
                summary["NO_AVAILABLE_AGENT"] += 1
            elif profile.current_shift_started_at is None:
                summary["NO_ACTIVE_SHIFT"] += 1
            elif (queue.requires_supervisor or queue.name == "supervisor_review") and (
                tenant_role
                not in {
                    TenantMembershipRole.SUPERVISOR,
                    TenantMembershipRole.ADMINISTRATOR,
                }
            ):
                summary["ROLE_MISMATCH"] += 1
            elif not self._skill_allowed_for_auto(queue.name, membership.skill_level):
                summary["SKILL_MISMATCH"] += 1
            elif metadata and metadata.get("minimum_skill_level") and (
                SKILL_RANK.get(membership.skill_level, 0)
                < SKILL_RANK.get(str(metadata["minimum_skill_level"]), 0)
            ):
                summary["SKILL_MISMATCH"] += 1
            elif await self._weighted_agent_workload(profile.id) >= self._effective_capacity(profile, queue):
                summary["NO_CAPACITY"] += 1
        return summary

    async def _count_active_queue_assignments(
        self,
        queue_id: uuid.UUID,
    ) -> int:
        result = await self.session.execute(
            select(func.count(TicketAssignment.id)).where(
                TicketAssignment.queue_id == queue_id,
                TicketAssignment.status == "active",
            )
        )
        return int(result.scalar_one())

    async def _count_queue_agents(
        self,
        *,
        queue_id: uuid.UUID,
        availability_status: str,
    ) -> int:
        result = await self.session.execute(
            select(func.count(SupportAgentProfile.id))
            .join(AgentQueueMembership)
            .where(
                AgentQueueMembership.queue_id == queue_id,
                AgentQueueMembership.is_active.is_(True),
                SupportAgentProfile.availability_status
                == availability_status,
                SupportAgentProfile.is_assignable.is_(True),
            )
        )
        return int(result.scalar_one())

    async def _queue_capacity_total(self, queue: SupportQueue) -> int:
        result = await self.session.execute(
            select(SupportAgentProfile)
            .join(AgentQueueMembership)
            .where(
                AgentQueueMembership.queue_id == queue.id,
                AgentQueueMembership.is_active.is_(True),
                SupportAgentProfile.is_assignable.is_(True),
            )
        )
        profiles = result.scalars().all()
        return sum(
            self._effective_capacity(profile, queue)
            for profile in profiles
        )

    async def _oldest_assignment_age_seconds(
        self,
        agent_profile_id: uuid.UUID,
    ) -> int | None:
        result = await self.session.execute(
            select(func.min(TicketAssignment.assigned_at)).where(
                TicketAssignment.agent_profile_id == agent_profile_id,
                TicketAssignment.status == "active",
            )
        )
        oldest = result.scalar_one_or_none()
        if oldest is None:
            return None
        return int((datetime.now(timezone.utc) - oldest).total_seconds())

    def _effective_capacity(
        self,
        profile: SupportAgentProfile,
        queue: SupportQueue,
    ) -> int:
        values = [
            value
            for value in (
                profile.max_active_assignments,
                queue.max_active_assignments_per_agent,
            )
            if value is not None
        ]
        return min(values) if values else DEFAULT_CAPACITY

    def _profile_capacity(self, profile: SupportAgentProfile) -> int:
        return profile.max_active_assignments or DEFAULT_CAPACITY

    @staticmethod
    def _active_membership(
        profile: SupportAgentProfile,
        queue_id: uuid.UUID,
    ) -> AgentQueueMembership | None:
        for membership in profile.memberships:
            if membership.queue_id == queue_id and membership.is_active:
                return membership
        return None

    def _validate_membership_restriction(
        self,
        *,
        profile: SupportAgentProfile,
        queue: SupportQueue,
        tenant_role: TenantMembershipRole,
        skill_level: str,
        responsibility_type: str,
        enforce_capacity_limit: bool = True,
    ) -> None:
        self._validate_skill_level(skill_level)
        if queue.name == "supervisor_review" and (
            tenant_role
            not in {
                TenantMembershipRole.SUPERVISOR,
                TenantMembershipRole.ADMINISTRATOR,
            }
        ):
            raise ResourceConflictError(
                "Supervisor review queue requires supervisor/admin users."
            )
        if queue.name == "fraud_review" and skill_level == "trainee":
            raise ResourceConflictError(
                "Fraud review requires senior or specialist skill."
            )
        
        active_memberships = [m for m in profile.memberships if m.is_active]
        
        # Max specialties check
        if enforce_capacity_limit and len(active_memberships) >= 3:
            raise ResourceConflictError(
                "Agent can have a maximum of 3 active specialties."
            )
            
        # Max 1 primary check
        if responsibility_type == "primary":
            has_primary = any(m.responsibility_type == "primary" for m in active_memberships)
            if has_primary:
                raise ResourceConflictError(
                    "Agent can have at most one primary specialty."
                )
                
        # Sensitive queues (Fraud Review, Payment Risk, Account Security, VIP Support) 
        # should not allow fallback.
        sensitive_queues = {"fraud_review", "payment_risk", "account_security", "vip_support"}
        if responsibility_type == "fallback" and queue.name in sensitive_queues:
            raise ResourceConflictError(
                f"Fallback responsibility is prohibited for sensitive queue '{queue.name}'."
            )

    @staticmethod
    def _skill_allowed_for_auto(queue_name: str, skill_level: str) -> bool:
        return skill_level in AUTOMATIC_ALLOWED_SKILLS.get(
            queue_name,
            {"standard", "senior", "specialist"},
        )

    @staticmethod
    def _validate_skill_level(skill_level: str) -> None:
        if skill_level not in SKILL_LEVELS:
            raise BusinessRuleError("Invalid queue skill level.")

    @staticmethod
    def _validate_assignment_source(source: str) -> None:
        if source not in ASSIGNMENT_SOURCES:
            raise BusinessRuleError("Invalid assignment source.")

    @staticmethod
    def _validate_queue_name(name: str) -> None:
        if not QUEUE_NAME_PATTERN.fullmatch(name):
            raise BusinessRuleError("Invalid support queue name.")
        if name not in CANONICAL_ESCALATION_QUEUES:
            raise BusinessRuleError(
                "Support queue name must match an existing escalation queue."
            )

    @staticmethod
    def _metadata_queue(metadata: dict[str, Any]) -> str | None:
        value = metadata.get("escalation_queue") or metadata.get(
            "recommended_queue"
        )
        return str(value) if value else None

    @staticmethod
    def _sanitize_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
        sanitized: dict[str, Any] = {}
        for key, value in metadata.items():
            key_text = str(key)
            if key_text in SENSITIVE_METADATA_KEYS:
                continue
            if any(fragment in key_text for fragment in ("secret", "token")):
                continue
            if isinstance(value, (str, int, float, bool)) or value is None:
                sanitized[key_text] = value
            elif isinstance(value, list):
                sanitized[key_text] = [
                    item
                    for item in value
                    if isinstance(item, (str, int, float, bool))
                ]
            elif isinstance(value, dict):
                sanitized[key_text] = {
                    str(inner_key): inner_value
                    for inner_key, inner_value in value.items()
                    if (
                        str(inner_key) not in SENSITIVE_METADATA_KEYS
                        and isinstance(
                            inner_value,
                            (str, int, float, bool, type(None)),
                        )
                    )
                }
        return sanitized

    @staticmethod
    def _selection_reason(queue: SupportQueue) -> str:
        if queue.name in RESTRICTED_SKILL_FIRST_QUEUES:
            return (
                "Selected by highest suitable skill, weighted workload, "
                "recent-assignment fairness, remaining capacity, then "
                "stable agent profile UUID."
            )
        return (
            "Selected by weighted workload, recent-assignment fairness, "
            "highest suitable skill, remaining capacity, then stable agent "
            "profile UUID."
        )

    @staticmethod
    def queue_to_read(queue: SupportQueue) -> SupportQueueRead:
        return SupportQueueRead.model_validate(queue)

    async def profile_to_read(
        self,
        profile: SupportAgentProfile,
    ) -> SupportAgentProfileRead:
        roles = await self.tenant_roles_by_user(
            tenant_id=profile.tenant_id,
            user_ids=[profile.user_id],
        )
        tenant_role = roles.get(profile.user_id)
        if tenant_role is None:
            raise ResourceNotFoundError("Tenant staff membership not found.")
        workload = await self._count_active_agent_assignments(profile.id)
        memberships = [
            AgentQueueMembershipRead(
                id=membership.id,
                created_at=membership.created_at,
                updated_at=membership.updated_at,
                agent_profile_id=membership.agent_profile_id,
                queue_id=membership.queue_id,
                queue_name=(
                    membership.queue.name
                    if membership.queue is not None
                    else None
                ),
                skill_level=membership.skill_level,
                responsibility_type=membership.responsibility_type,
                is_active=membership.is_active,
            )
            for membership in profile.memberships
        ]
        return SupportAgentProfileRead(
            id=profile.id,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
            user_id=profile.user_id,
            user_full_name=profile.user.full_name,
            user_role=tenant_role.value,
            user_is_active=profile.user.is_active,
            availability_status=profile.availability_status,
            is_assignable=profile.is_assignable,
            max_active_assignments=profile.max_active_assignments,
            current_shift_started_at=profile.current_shift_started_at,
            active_workload=workload,
            queue_memberships=memberships,
        )

    @staticmethod
    def assignment_to_read(
        assignment: TicketAssignment,
        *,
        created: bool = True,
    ) -> TicketAssignmentRead:
        return TicketAssignmentRead(
            id=assignment.id,
            created_at=assignment.created_at,
            updated_at=assignment.updated_at,
            ticket_id=assignment.ticket_id,
            queue_id=assignment.queue_id,
            queue_name=assignment.queue.name,
            agent_profile_id=assignment.agent_profile_id,
            agent_user_id=assignment.agent_profile.user_id,
            agent_full_name=assignment.agent_profile.user.full_name,
            assigned_by_user_id=assignment.assigned_by_user_id,
            assignment_source=assignment.assignment_source,
            assignment_reason=assignment.assignment_reason,
            status=assignment.status,
            assigned_at=assignment.assigned_at,
            unassigned_at=assignment.unassigned_at,
            created=created,
        )

    def queue_entry_to_read(
        self,
        entry: TicketQueueEntry,
    ) -> TicketQueueEntryRead:
        return TicketQueueEntryRead(
            id=entry.id,
            created_at=entry.created_at,
            updated_at=entry.updated_at,
            ticket_id=entry.ticket_id,
            queue_id=entry.queue_id,
            queue_name=entry.queue.name if entry.queue else "",
            status=entry.status,
            required_support_role=entry.required_support_role,
            priority_rank=entry.priority_rank,
            sla_risk_rank=entry.sla_risk_rank,
            scheduling_reason=entry.scheduling_reason,
            assignment_method=entry.assignment_method,
            metadata_json=entry.metadata_json,
            entered_at=entry.entered_at,
            assigned_at=entry.assigned_at,
        )

    @staticmethod
    def event_to_read(
        event: TicketAssignmentEvent,
    ) -> TicketAssignmentEventRead:
        return TicketAssignmentEventRead.model_validate(event)
