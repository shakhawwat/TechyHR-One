from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import String, cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import BusinessRuleError, ResourceConflictError, ResourceNotFoundError
from app.models.agent_queue_membership import AgentQueueMembership
from app.models.staff_lifecycle_audit_event import (
    StaffLifecycleAuditEvent,
    StaffLifecycleEventType,
)
from app.models.support_agent import SupportAgentProfile
from app.models.tenant import TenantMembership, TenantMembershipRole
from app.models.ticket_assignment import TicketAssignment
from app.models.user import User
from app.schemas.assignment import AgentQueueMembershipRead, SupportAgentProfileRead
from app.schemas.employee import EmployeeRead, EmployeeUpdate


STAFF_ROLES = {
    TenantMembershipRole.ADMINISTRATOR,
    TenantMembershipRole.SUPERVISOR,
    TenantMembershipRole.SUPPORT_AGENT,
}


class EmployeeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _ensure_admin(actor_role: TenantMembershipRole) -> None:
        if actor_role != TenantMembershipRole.ADMINISTRATOR:
            raise BusinessRuleError("Only tenant administrators can manage employees.")

    async def list_employees(
        self,
        *,
        tenant_id: uuid.UUID,
        page: int = 1,
        page_size: int = 50,
        search: str | None = None,
    ) -> tuple[list[EmployeeRead], int]:
        filters = [
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.role.in_(STAFF_ROLES),
        ]
        normalized_search = search.strip() if search else ""
        if normalized_search:
            pattern = f"%{normalized_search.lower()}%"
            filters.append(
                func.lower(User.full_name).like(pattern)
                | func.lower(User.email).like(pattern)
                | func.lower(cast(TenantMembership.role, String)).like(pattern)
            )

        total = int(
            (
                await self.session.execute(
                    select(func.count(TenantMembership.id))
                    .join(User, User.id == TenantMembership.user_id)
                    .where(*filters)
                )
            ).scalar_one()
        )
        result = await self.session.execute(
            select(TenantMembership)
            .join(User, User.id == TenantMembership.user_id)
            .where(
                *filters,
            )
            .options(selectinload(TenantMembership.user))
            .order_by(TenantMembership.created_at, TenantMembership.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        memberships = list(result.scalars().all())
        profiles_by_user = await self._profiles_by_user(
            tenant_id=tenant_id,
            user_ids=[membership.user_id for membership in memberships],
        )
        workloads = await self._active_workloads_for_profiles(
            [profile.id for profile in profiles_by_user.values()]
        )
        return [
            self._employee_to_read(
                membership=membership,
                profile=profiles_by_user.get(membership.user_id),
                workload=workloads.get(
                    profiles_by_user[membership.user_id].id,
                    0,
                )
                if membership.user_id in profiles_by_user
                else 0,
            )
            for membership in memberships
        ], total

    async def update_employee(
        self,
        *,
        tenant_id: uuid.UUID,
        membership_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        actor_role: TenantMembershipRole,
        payload: EmployeeUpdate,
    ) -> EmployeeRead:
        self._ensure_admin(actor_role)
        membership = await self._get_membership(
            tenant_id=tenant_id,
            membership_id=membership_id,
        )

        if payload.role == TenantMembershipRole.CUSTOMER:
            raise BusinessRuleError("Customers are not managed through employee lifecycle.")

        next_role = payload.role or membership.role
        next_active = (
            payload.is_active
            if payload.is_active is not None
            else membership.is_active
        )
        await self._ensure_last_admin_safe(
            tenant_id=tenant_id,
            membership=membership,
            next_role=next_role,
            next_active=next_active,
        )

        old_role = membership.role
        old_active = membership.is_active

        if payload.role is not None:
            membership.role = payload.role
        if payload.is_active is not None:
            membership.is_active = payload.is_active

        profile = await self._profile_for_user(
            tenant_id=tenant_id,
            user_id=membership.user_id,
        )
        if membership.role == TenantMembershipRole.SUPPORT_AGENT and membership.is_active:
            profile = await self._ensure_support_agent_profile(membership)
        elif profile is not None:
            await self._disable_profile_for_non_agent(profile)

        self._record_lifecycle_events(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            membership=membership,
            old_role=old_role,
            old_active=old_active,
        )

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError("Employee update conflicts with existing data.") from exc

        membership = await self._get_membership(
            tenant_id=tenant_id,
            membership_id=membership_id,
        )
        profile = await self._profile_for_user(
            tenant_id=tenant_id,
            user_id=membership.user_id,
        )
        workload = 0
        if profile is not None:
            workloads = await self._active_workloads_for_profiles([profile.id])
            workload = workloads.get(profile.id, 0)
        return self._employee_to_read(
            membership=membership,
            profile=profile,
            workload=workload,
        )

    def _record_lifecycle_events(
        self,
        *,
        tenant_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        membership: TenantMembership,
        old_role: TenantMembershipRole,
        old_active: bool,
    ) -> None:
        if old_role != membership.role:
            self.session.add(
                StaffLifecycleAuditEvent(
                    tenant_id=tenant_id,
                    event_type=StaffLifecycleEventType.EMPLOYEE_ROLE_CHANGED,
                    actor_user_id=actor_user_id,
                    subject_user_id=membership.user_id,
                    membership_id=membership.id,
                    old_role=old_role.value,
                    new_role=membership.role.value,
                    metadata_json={},
                )
            )

        if old_active and not membership.is_active:
            self.session.add(
                StaffLifecycleAuditEvent(
                    tenant_id=tenant_id,
                    event_type=StaffLifecycleEventType.EMPLOYEE_DEACTIVATED,
                    actor_user_id=actor_user_id,
                    subject_user_id=membership.user_id,
                    membership_id=membership.id,
                    old_role=old_role.value,
                    new_role=membership.role.value,
                    metadata_json={},
                )
            )
        elif not old_active and membership.is_active:
            self.session.add(
                StaffLifecycleAuditEvent(
                    tenant_id=tenant_id,
                    event_type=StaffLifecycleEventType.EMPLOYEE_REACTIVATED,
                    actor_user_id=actor_user_id,
                    subject_user_id=membership.user_id,
                    membership_id=membership.id,
                    old_role=old_role.value,
                    new_role=membership.role.value,
                    metadata_json={},
                )
            )

    async def _get_membership(
        self,
        *,
        tenant_id: uuid.UUID,
        membership_id: uuid.UUID,
    ) -> TenantMembership:
        result = await self.session.execute(
            select(TenantMembership)
            .where(
                TenantMembership.id == membership_id,
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.role.in_(STAFF_ROLES),
            )
            .options(selectinload(TenantMembership.user))
        )
        membership = result.scalar_one_or_none()
        if membership is None:
            raise ResourceNotFoundError("Employee membership not found.")
        return membership

    async def _ensure_last_admin_safe(
        self,
        *,
        tenant_id: uuid.UUID,
        membership: TenantMembership,
        next_role: TenantMembershipRole,
        next_active: bool,
    ) -> None:
        if (
            membership.role != TenantMembershipRole.ADMINISTRATOR
            or not membership.is_active
            or (next_role == TenantMembershipRole.ADMINISTRATOR and next_active)
        ):
            return
        count = (
            await self.session.execute(
                select(func.count(TenantMembership.id)).where(
                    TenantMembership.tenant_id == tenant_id,
                    TenantMembership.role == TenantMembershipRole.ADMINISTRATOR,
                    TenantMembership.is_active.is_(True),
                )
            )
        ).scalar_one()
        if count <= 1:
            raise BusinessRuleError(
                "A tenant must retain at least one active administrator."
            )

    async def _profiles_by_user(
        self,
        *,
        tenant_id: uuid.UUID,
        user_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, SupportAgentProfile]:
        if not user_ids:
            return {}
        result = await self.session.execute(
            select(SupportAgentProfile)
            .where(
                SupportAgentProfile.tenant_id == tenant_id,
                SupportAgentProfile.user_id.in_(user_ids),
            )
            .options(
                selectinload(SupportAgentProfile.user),
                selectinload(SupportAgentProfile.memberships).selectinload(
                    AgentQueueMembership.queue
                ),
            )
        )
        return {profile.user_id: profile for profile in result.scalars().all()}

    async def _profiles_for_tenant(
        self,
        *,
        tenant_id: uuid.UUID,
    ) -> dict[uuid.UUID, SupportAgentProfile]:
        result = await self.session.execute(
            select(SupportAgentProfile)
            .join(
                TenantMembership,
                (TenantMembership.tenant_id == SupportAgentProfile.tenant_id)
                & (TenantMembership.user_id == SupportAgentProfile.user_id),
            )
            .where(
                SupportAgentProfile.tenant_id == tenant_id,
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.role.in_(STAFF_ROLES),
            )
            .options(
                selectinload(SupportAgentProfile.user),
                selectinload(SupportAgentProfile.memberships).selectinload(
                    AgentQueueMembership.queue
                ),
            )
        )
        return {profile.user_id: profile for profile in result.scalars().all()}

    async def _profile_for_user(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SupportAgentProfile | None:
        return (
            await self._profiles_by_user(
                tenant_id=tenant_id,
                user_ids=[user_id],
            )
        ).get(user_id)

    async def _ensure_support_agent_profile(
        self,
        membership: TenantMembership,
    ) -> SupportAgentProfile:
        profile = await self._profile_for_user(
            tenant_id=membership.tenant_id,
            user_id=membership.user_id,
        )
        if profile is not None:
            profile.is_assignable = True
            return profile
        profile = SupportAgentProfile(
            tenant_id=membership.tenant_id,
            user_id=membership.user_id,
            availability_status="offline",
            is_assignable=True,
            max_active_assignments=10,
        )
        self.session.add(profile)
        await self.session.flush()
        return profile

    async def _disable_profile_for_non_agent(
        self,
        profile: SupportAgentProfile,
    ) -> None:
        profile.is_assignable = False
        profile.availability_status = "offline"
        for queue_membership in profile.memberships:
            queue_membership.is_active = False

    async def _active_workloads_for_profiles(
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

    def _employee_to_read(
        self,
        *,
        membership: TenantMembership,
        profile: SupportAgentProfile | None,
        workload: int,
    ) -> EmployeeRead:
        support_agent_profile = None
        if profile is not None:
            support_agent_profile = SupportAgentProfileRead(
                id=profile.id,
                created_at=profile.created_at,
                updated_at=profile.updated_at,
                user_id=profile.user_id,
                user_full_name=membership.user.full_name,
                user_role=membership.role.value,
                user_is_active=membership.user.is_active,
                availability_status=profile.availability_status,
                is_assignable=profile.is_assignable,
                max_active_assignments=profile.max_active_assignments,
                current_shift_started_at=profile.current_shift_started_at,
                active_workload=workload,
                queue_memberships=[
                    AgentQueueMembershipRead(
                        id=queue_membership.id,
                        created_at=queue_membership.created_at,
                        updated_at=queue_membership.updated_at,
                        agent_profile_id=queue_membership.agent_profile_id,
                        queue_id=queue_membership.queue_id,
                        queue_name=(
                            queue_membership.queue.name
                            if queue_membership.queue is not None
                            else None
                        ),
                        skill_level=queue_membership.skill_level,
                        responsibility_type=queue_membership.responsibility_type,
                        is_active=queue_membership.is_active,
                    )
                    for queue_membership in profile.memberships
                ],
            )

        return EmployeeRead(
            id=membership.id,
            created_at=membership.created_at,
            updated_at=membership.updated_at,
            membership_id=membership.id,
            tenant_id=membership.tenant_id,
            user_id=membership.user_id,
            email=membership.user.email,
            full_name=membership.user.full_name,
            role=membership.role,
            is_active=membership.is_active,
            support_agent_profile=support_agent_profile,
        )
