from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ResourceConflictError, ResourceNotFoundError
from app.models.agent_run import AgentRun
from app.models.agent_queue_membership import AgentQueueMembership
from app.models.approval_request import ApprovalRequest
from app.models.notification import Notification
from app.models.notification_delivery_attempt import (
    NotificationDeliveryAttempt,
)
from app.models.notification_recipient import NotificationRecipient
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.ticket import Ticket
from app.models.ticket_assignment import TicketAssignment
from app.models.tenant import TenantMembership, TenantMembershipRole
from app.models.user import User


NOTIFICATION_TYPES = {
    "ticket_assigned",
    "ticket_reassigned",
    "ticket_unassigned",
    "approval_required",
    "supervisor_review_required",
    "sla_warning",
    "sla_breached",
    "automatic_assignment_failed",
    "capacity_override",
    "ticket_waiting_for_customer",
    "ticket_waiting_for_approval",
    "ticket_resolved",
    "ticket_closed",
    "ticket_reopened",
}
CATEGORIES = {"assignment", "approval", "escalation", "sla", "system"}
PRIORITIES = {"low", "normal", "high", "urgent"}
RECIPIENT_TYPES = {
    "direct",
    "queue_member",
    "supervisor",
    "admin",
    "assigned_agent",
}
SENSITIVE_METADATA_KEYS = {
    "message",
    "content",
    "customer_message",
    "triggering_message",
    "payment_details",
    "card_number",
    "bank_account",
    "secret",
    "token",
}


class NotificationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_notification(
        self,
        *,
        notification_type: str,
        category: str,
        priority: str,
        title: str,
        message: str,
        deduplication_key: str | None,
        metadata_json: dict[str, Any] | None = None,
        ticket_id: uuid.UUID | None = None,
        assignment_id: uuid.UUID | None = None,
        approval_request_id: uuid.UUID | None = None,
        queue_id: uuid.UUID | None = None,
        source_event_type: str | None = None,
        expires_at: datetime | None = None,
    ) -> tuple[Notification, bool]:
        self._validate_notification_fields(
            notification_type=notification_type,
            category=category,
            priority=priority,
        )

        if deduplication_key is not None:
            existing = await self.get_notification_by_deduplication_key(
                deduplication_key
            )
            if existing is not None:
                return existing, False

        notification = Notification(
            notification_type=notification_type,
            category=category,
            priority=priority,
            title=title,
            message=message,
            ticket_id=ticket_id,
            assignment_id=assignment_id,
            approval_request_id=approval_request_id,
            queue_id=queue_id,
            source_event_type=source_event_type,
            deduplication_key=deduplication_key,
            metadata_json=self.sanitize_metadata(metadata_json or {}),
            expires_at=expires_at,
        )
        self.session.add(notification)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            if deduplication_key is not None:
                existing = await self.get_notification_by_deduplication_key(
                    deduplication_key
                )
                if existing is not None:
                    return existing, False
            raise ResourceConflictError(
                "Notification conflicts with existing data."
            ) from exc

        return notification, True

    async def notify_users(
        self,
        *,
        notification: Notification,
        users: list[User],
        recipient_type: str = "direct",
    ) -> list[NotificationRecipient]:
        if recipient_type not in RECIPIENT_TYPES:
            raise ResourceConflictError("Invalid notification recipient type.")

        recipients: list[NotificationRecipient] = []
        seen: set[uuid.UUID] = set()
        for user in users:
            if user.id in seen:
                continue
            seen.add(user.id)
            if not user.is_active:
                continue
            existing = await self._get_recipient(
                notification.id,
                user.id,
            )
            if existing is not None:
                recipients.append(existing)
                continue
            recipient = NotificationRecipient(
                notification_id=notification.id,
                user_id=user.id,
                recipient_type=recipient_type,
                delivery_status="delivered",
            )
            self.session.add(recipient)
            await self.session.flush()
            self.session.add(
                NotificationDeliveryAttempt(
                    notification_recipient_id=recipient.id,
                    channel="in_app",
                    attempt_number=1,
                    status="delivered",
                )
            )
            recipients.append(recipient)

        return recipients

    async def notify_queue_members(
        self,
        *,
        notification: Notification,
        queue_id: uuid.UUID,
    ) -> list[NotificationRecipient]:
        users = await self._active_queue_member_users(queue_id)
        return await self.notify_users(
            notification=notification,
            users=users,
            recipient_type="queue_member",
        )

    async def notify_supervisors(
        self,
        *,
        notification: Notification,
        prefer_queue_id: uuid.UUID | None = None,
    ) -> list[NotificationRecipient]:
        tenant_id = await self._notification_tenant_id(notification)
        users = (
            await self._active_queue_supervisor_users(prefer_queue_id)
            if prefer_queue_id is not None
            else []
        )
        if not users:
            users = await self._active_supervisor_users(tenant_id)
        return await self.notify_users(
            notification=notification,
            users=users,
            recipient_type="supervisor",
        )

    async def notify_assigned_agent(
        self,
        *,
        notification: Notification,
        assignment: TicketAssignment,
    ) -> list[NotificationRecipient]:
        return await self.notify_users(
            notification=notification,
            users=[assignment.agent_profile.user],
            recipient_type="assigned_agent",
        )

    async def list_user_notifications(
        self,
        *,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
        unread_only: bool = False,
        category: str | None = None,
        priority: str | None = None,
        notification_type: str | None = None,
        ticket_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
        include_dismissed: bool = False,
    ) -> tuple[list[NotificationRecipient], int]:
        priority_rank = case(
            (Notification.priority == "urgent", 0),
            (Notification.priority == "high", 1),
            (Notification.priority == "normal", 2),
            else_=3,
        )
        unread_rank = case(
            (NotificationRecipient.read_at.is_(None), 0),
            else_=1,
        )
        filters = [
            NotificationRecipient.user_id == user_id,
            NotificationRecipient.delivery_status == "delivered",
        ]
        if tenant_id is not None:
            filters.append(
                or_(
                    Ticket.tenant_id == tenant_id,
                    SupportQueue.tenant_id == tenant_id,
                )
            )
        if not include_dismissed:
            filters.append(NotificationRecipient.dismissed_at.is_(None))
        if unread_only:
            filters.append(NotificationRecipient.read_at.is_(None))
        if category is not None:
            filters.append(Notification.category == category)
        if priority is not None:
            filters.append(Notification.priority == priority)
        if notification_type is not None:
            filters.append(Notification.notification_type == notification_type)
        if ticket_id is not None:
            filters.append(Notification.ticket_id == ticket_id)

        count_result = await self.session.execute(
            select(func.count(NotificationRecipient.id))
            .join(NotificationRecipient.notification)
            .outerjoin(Ticket, Notification.ticket_id == Ticket.id)
            .outerjoin(SupportQueue, Notification.queue_id == SupportQueue.id)
            .where(*filters)
        )
        total = int(count_result.scalar_one())
        result = await self.session.execute(
            select(NotificationRecipient)
            .join(NotificationRecipient.notification)
            .outerjoin(Ticket, Notification.ticket_id == Ticket.id)
            .outerjoin(SupportQueue, Notification.queue_id == SupportQueue.id)
            .where(*filters)
            .options(
                selectinload(NotificationRecipient.notification),
                selectinload(NotificationRecipient.delivery_attempts),
            )
            .order_by(
                unread_rank,
                priority_rank,
                Notification.created_at.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all()), total

    async def get_user_notification(
        self,
        *,
        notification_recipient_id: uuid.UUID,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> NotificationRecipient:
        filters = [
            NotificationRecipient.id == notification_recipient_id,
            NotificationRecipient.user_id == user_id,
        ]
        if tenant_id is not None:
            filters.append(
                or_(
                    Ticket.tenant_id == tenant_id,
                    SupportQueue.tenant_id == tenant_id,
                )
            )
        result = await self.session.execute(
            select(NotificationRecipient)
            .join(NotificationRecipient.notification)
            .outerjoin(Ticket, Notification.ticket_id == Ticket.id)
            .outerjoin(SupportQueue, Notification.queue_id == SupportQueue.id)
            .where(*filters)
            .options(
                selectinload(NotificationRecipient.notification),
                selectinload(NotificationRecipient.delivery_attempts),
            )
        )
        recipient = result.scalar_one_or_none()
        if recipient is None:
            raise ResourceNotFoundError("Notification not found.")
        return recipient

    async def mark_read(
        self,
        *,
        notification_recipient_id: uuid.UUID,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> NotificationRecipient:
        recipient = await self.get_user_notification(
            notification_recipient_id=notification_recipient_id,
            user_id=user_id,
            tenant_id=tenant_id,
        )
        if recipient.read_at is None:
            recipient.read_at = datetime.now(timezone.utc)
            await self.session.commit()
            await self.session.refresh(recipient)
        return recipient

    async def mark_all_read(
        self, *, user_id: uuid.UUID, tenant_id: uuid.UUID | None = None
    ) -> int:
        recipients, _ = await self.list_user_notifications(
            user_id=user_id,
            tenant_id=tenant_id,
            unread_only=True,
            limit=100,
            offset=0,
        )
        now = datetime.now(timezone.utc)
        changed = 0
        for recipient in recipients:
            if recipient.read_at is None:
                recipient.read_at = now
                changed += 1
        await self.session.commit()
        return changed

    async def acknowledge(
        self,
        *,
        notification_recipient_id: uuid.UUID,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> NotificationRecipient:
        recipient = await self.get_user_notification(
            notification_recipient_id=notification_recipient_id,
            user_id=user_id,
            tenant_id=tenant_id,
        )
        now = datetime.now(timezone.utc)
        changed = False
        if recipient.read_at is None:
            recipient.read_at = now
            changed = True
        if recipient.acknowledged_at is None:
            recipient.acknowledged_at = now
            changed = True
        if changed:
            await self.session.commit()
            await self.session.refresh(recipient)
        return recipient

    async def dismiss(
        self,
        *,
        notification_recipient_id: uuid.UUID,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> NotificationRecipient:
        recipient = await self.get_user_notification(
            notification_recipient_id=notification_recipient_id,
            user_id=user_id,
            tenant_id=tenant_id,
        )
        if recipient.dismissed_at is None:
            recipient.dismissed_at = datetime.now(timezone.utc)
            await self.session.commit()
            await self.session.refresh(recipient)
        return recipient

    async def unread_count(
        self, *, user_id: uuid.UUID, tenant_id: uuid.UUID | None = None
    ) -> int:
        filters = [
            NotificationRecipient.user_id == user_id,
            NotificationRecipient.read_at.is_(None),
            NotificationRecipient.dismissed_at.is_(None),
            NotificationRecipient.delivery_status == "delivered",
        ]
        if tenant_id is not None:
            filters.append(
                or_(
                    Ticket.tenant_id == tenant_id,
                    SupportQueue.tenant_id == tenant_id,
                )
            )
        result = await self.session.execute(
            select(func.count(NotificationRecipient.id))
            .join(NotificationRecipient.notification)
            .outerjoin(Ticket, Notification.ticket_id == Ticket.id)
            .outerjoin(SupportQueue, Notification.queue_id == SupportQueue.id)
            .where(*filters)
        )
        return int(result.scalar_one())

    async def create_assignment_notification(
        self,
        *,
        assignment: TicketAssignment,
        notification_type: str = "ticket_assigned",
        priority: str = "normal",
        source_event_type: str = "assigned",
        commit: bool = True,
    ) -> tuple[Notification, bool]:
        notification, created = await self.create_notification(
            notification_type=notification_type,
            category="assignment",
            priority=priority,
            title=self._assignment_title(notification_type),
            message=(
                f"Ticket {assignment.ticket_id} was assigned in "
                f"{assignment.queue.name}."
            ),
            ticket_id=assignment.ticket_id,
            assignment_id=assignment.id,
            queue_id=assignment.queue_id,
            source_event_type=source_event_type,
            deduplication_key=(
                f"assignment:{assignment.id}:{source_event_type}"
            ),
            metadata_json={
                "queue": assignment.queue.name,
                "assignment_source": assignment.assignment_source,
                "event_type": source_event_type,
            },
        )
        if created:
            await self.notify_assigned_agent(
                notification=notification,
                assignment=assignment,
            )
            if commit:
                await self.session.commit()
        return notification, created

    async def create_reassignment_notification(
        self,
        *,
        old_assignment: TicketAssignment,
        new_assignment: TicketAssignment,
        commit: bool = True,
    ) -> tuple[Notification, bool]:
        notification, created = await self.create_notification(
            notification_type="ticket_reassigned",
            category="assignment",
            priority="normal",
            title="Ticket reassigned",
            message=f"Ticket {new_assignment.ticket_id} was reassigned.",
            ticket_id=new_assignment.ticket_id,
            assignment_id=new_assignment.id,
            queue_id=new_assignment.queue_id,
            source_event_type="reassigned",
            deduplication_key=(
                f"assignment:{old_assignment.id}:reassigned:"
                f"{new_assignment.id}"
            ),
            metadata_json={
                "from_queue_id": str(old_assignment.queue_id),
                "to_queue": new_assignment.queue.name,
            },
        )
        if created:
            await self.notify_users(
                notification=notification,
                users=[
                    old_assignment.agent_profile.user,
                    new_assignment.agent_profile.user,
                ],
                recipient_type="assigned_agent",
            )
            if commit:
                await self.session.commit()
        return notification, created

    async def create_unassignment_notification(
        self,
        *,
        assignment: TicketAssignment,
        commit: bool = True,
    ) -> tuple[Notification, bool]:
        notification, created = await self.create_notification(
            notification_type="ticket_unassigned",
            category="assignment",
            priority="normal",
            title="Ticket unassigned",
            message=f"Ticket {assignment.ticket_id} was unassigned.",
            ticket_id=assignment.ticket_id,
            assignment_id=assignment.id,
            queue_id=assignment.queue_id,
            source_event_type="unassigned",
            deduplication_key=f"assignment:{assignment.id}:unassigned",
            metadata_json={"queue_id": str(assignment.queue_id)},
        )
        if created:
            await self.notify_users(
                notification=notification,
                users=[assignment.agent_profile.user],
                recipient_type="assigned_agent",
            )
            if commit:
                await self.session.commit()
        return notification, created

    async def create_approval_notification(
        self,
        *,
        approval: ApprovalRequest,
        commit: bool = True,
    ) -> tuple[Notification, bool]:
        metadata = approval.approval_metadata or {}
        agent_run = await self.session.get(AgentRun, approval.agent_run_id)
        if agent_run is None:
            raise ResourceNotFoundError("Agent run not found.")
        tenant_id = await self._ticket_tenant_id(agent_run.ticket_id)
        queue = await self._queue_from_metadata(
            metadata,
            tenant_id=tenant_id,
        )
        priority = self._priority_from_escalation(
            metadata.get("escalation_priority")
        )
        notification_type = (
            "supervisor_review_required"
            if metadata.get("requires_supervisor")
            else "approval_required"
        )
        notification, created = await self.create_notification(
            notification_type=notification_type,
            category=(
                "escalation"
                if notification_type == "supervisor_review_required"
                else "approval"
            ),
            priority=priority,
            title=(
                "Supervisor review required"
                if notification_type == "supervisor_review_required"
                else "Approval required"
            ),
            message="A support recommendation is waiting for review.",
            ticket_id=agent_run.ticket_id,
            approval_request_id=approval.id,
            queue_id=queue.id if queue is not None else None,
            source_event_type="approval_created",
            deduplication_key=f"approval:{approval.id}:required",
            metadata_json={
                "action_type": metadata.get("action_type"),
                "intent": metadata.get("intent"),
                "escalation_queue": metadata.get("escalation_queue"),
                "escalation_priority": metadata.get(
                    "escalation_priority"
                ),
                "requires_supervisor": metadata.get(
                    "requires_supervisor"
                ),
                "sla_due_at": metadata.get("sla_due_at"),
            },
        )
        if created:
            await self.notify_supervisors(
                notification=notification,
                prefer_queue_id=queue.id if queue is not None else None,
            )
            if commit:
                await self.session.commit()
        return notification, created

    async def create_sla_warning(
        self,
        *,
        ticket_id: uuid.UUID,
        sla_due_at: datetime,
        priority: str,
        metadata_json: dict[str, Any],
        commit: bool = True,
    ) -> tuple[Notification, bool]:
        return await self._create_sla_notification(
            notification_type="sla_warning",
            title="SLA warning",
            ticket_id=ticket_id,
            sla_due_at=sla_due_at,
            priority=priority,
            metadata_json=metadata_json,
            commit=commit,
        )

    async def create_sla_breach(
        self,
        *,
        ticket_id: uuid.UUID,
        sla_due_at: datetime,
        priority: str,
        metadata_json: dict[str, Any],
        commit: bool = True,
    ) -> tuple[Notification, bool]:
        return await self._create_sla_notification(
            notification_type="sla_breached",
            title="SLA breached",
            ticket_id=ticket_id,
            sla_due_at=sla_due_at,
            priority=priority,
            metadata_json=metadata_json,
            commit=commit,
        )

    async def create_assignment_failure_notification(
        self,
        *,
        ticket_id: uuid.UUID,
        queue_id: uuid.UUID | None,
        reason_code: str,
        metadata_json: dict[str, Any] | None = None,
        commit: bool = True,
    ) -> tuple[Notification, bool]:
        notification, created = await self.create_notification(
            notification_type="automatic_assignment_failed",
            category="system",
            priority="high",
            title="Automatic assignment failed",
            message="No eligible agent was available for assignment.",
            ticket_id=ticket_id,
            queue_id=queue_id,
            source_event_type="automatic_assignment_failed",
            deduplication_key=(
                f"auto-assignment-failed:{ticket_id}:{queue_id}:"
                f"{reason_code}"
            ),
            metadata_json={
                **(metadata_json or {}),
                "reason_code": reason_code,
            },
        )
        if created:
            await self.notify_supervisors(notification=notification)
            if commit:
                await self.session.commit()
        return notification, created

    async def list_ticket_notifications(
        self,
        ticket_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> list[Notification]:
        result = await self.session.execute(
            select(Notification)
            .join(Ticket, Notification.ticket_id == Ticket.id)
            .where(
                Notification.ticket_id == ticket_id,
                Ticket.tenant_id == tenant_id,
            )
            .order_by(Notification.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_notification_by_deduplication_key(
        self,
        deduplication_key: str,
    ) -> Notification | None:
        result = await self.session.execute(
            select(Notification).where(
                Notification.deduplication_key == deduplication_key
            )
        )
        return result.scalar_one_or_none()

    async def _create_sla_notification(
        self,
        *,
        notification_type: str,
        title: str,
        ticket_id: uuid.UUID,
        sla_due_at: datetime,
        priority: str,
        metadata_json: dict[str, Any],
        commit: bool,
    ) -> tuple[Notification, bool]:
        tenant_id = await self._ticket_tenant_id(ticket_id)
        queue = await self._queue_from_metadata(
            metadata_json,
            tenant_id=tenant_id,
        )
        suffix = "warning" if notification_type == "sla_warning" else "breach"
        notification, created = await self.create_notification(
            notification_type=notification_type,
            category="sla",
            priority=priority,
            title=title,
            message=f"{title} for ticket {ticket_id}.",
            ticket_id=ticket_id,
            queue_id=queue.id if queue is not None else None,
            source_event_type=notification_type,
            deduplication_key=f"sla-{suffix}:{ticket_id}:{sla_due_at.isoformat()}",
            metadata_json={
                **metadata_json,
                "sla_due_at": sla_due_at.isoformat(),
            },
        )
        if created:
            await self.notify_supervisors(
                notification=notification,
                prefer_queue_id=queue.id if queue is not None else None,
            )
            if commit:
                await self.session.commit()
        return notification, created

    async def _get_recipient(
        self,
        notification_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> NotificationRecipient | None:
        result = await self.session.execute(
            select(NotificationRecipient).where(
                NotificationRecipient.notification_id == notification_id,
                NotificationRecipient.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def _active_supervisor_users(
        self,
        tenant_id: uuid.UUID,
    ) -> list[User]:
        result = await self.session.execute(
            select(User)
            .join(TenantMembership, TenantMembership.user_id == User.id)
            .where(
                User.is_active.is_(True),
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.is_active.is_(True),
                TenantMembership.role.in_(
                    {
                        TenantMembershipRole.SUPERVISOR,
                        TenantMembershipRole.ADMINISTRATOR,
                    }
                ),
            )
            .order_by(User.created_at)
        )
        return list(result.scalars().all())

    async def _active_queue_member_users(
        self,
        queue_id: uuid.UUID,
    ) -> list[User]:
        result = await self.session.execute(
            select(User)
            .join(SupportAgentProfile, SupportAgentProfile.user_id == User.id)
            .join(
                AgentQueueMembership,
                AgentQueueMembership.agent_profile_id
                == SupportAgentProfile.id,
            )
            .join(
                TenantMembership,
                (TenantMembership.user_id == User.id)
                & (
                    TenantMembership.tenant_id
                    == SupportAgentProfile.tenant_id
                ),
            )
            .where(
                AgentQueueMembership.queue_id == queue_id,
                AgentQueueMembership.is_active.is_(True),
                SupportAgentProfile.is_assignable.is_(True),
                User.is_active.is_(True),
                TenantMembership.is_active.is_(True),
                TenantMembership.role.in_(
                    {
                        TenantMembershipRole.SUPPORT_AGENT,
                        TenantMembershipRole.SUPERVISOR,
                        TenantMembershipRole.ADMINISTRATOR,
                    }
                ),
            )
            .order_by(User.created_at)
        )
        return list(result.scalars().all())

    async def _active_queue_supervisor_users(
        self,
        queue_id: uuid.UUID | None,
    ) -> list[User]:
        if queue_id is None:
            return []
        result = await self.session.execute(
            select(User)
            .join(SupportAgentProfile, SupportAgentProfile.user_id == User.id)
            .join(
                AgentQueueMembership,
                AgentQueueMembership.agent_profile_id
                == SupportAgentProfile.id,
            )
            .join(
                TenantMembership,
                (TenantMembership.user_id == User.id)
                & (
                    TenantMembership.tenant_id
                    == SupportAgentProfile.tenant_id
                ),
            )
            .where(
                AgentQueueMembership.queue_id == queue_id,
                AgentQueueMembership.is_active.is_(True),
                SupportAgentProfile.is_assignable.is_(True),
                User.is_active.is_(True),
                TenantMembership.is_active.is_(True),
                TenantMembership.role.in_(
                    {
                        TenantMembershipRole.SUPERVISOR,
                        TenantMembershipRole.ADMINISTRATOR,
                    }
                ),
            )
            .order_by(User.created_at)
        )
        return list(result.scalars().all())

    async def _ticket_tenant_id(self, ticket_id: uuid.UUID) -> uuid.UUID:
        result = await self.session.execute(
            select(Ticket.tenant_id).where(Ticket.id == ticket_id)
        )
        tenant_id = result.scalar_one_or_none()
        if tenant_id is None:
            raise ResourceNotFoundError("Ticket not found.")
        return tenant_id

    async def _notification_tenant_id(
        self,
        notification: Notification,
    ) -> uuid.UUID:
        if notification.ticket_id is not None:
            return await self._ticket_tenant_id(notification.ticket_id)
        if notification.queue_id is not None:
            result = await self.session.execute(
                select(SupportQueue.tenant_id).where(
                    SupportQueue.id == notification.queue_id
                )
            )
            tenant_id = result.scalar_one_or_none()
            if tenant_id is not None:
                return tenant_id
        raise ResourceNotFoundError("Notification tenant could not be resolved.")

    async def _queue_from_metadata(
        self,
        metadata: dict[str, Any],
        *,
        tenant_id: uuid.UUID,
    ) -> SupportQueue | None:
        queue_name = metadata.get("escalation_queue") or metadata.get(
            "recommended_queue"
        )
        if not queue_name:
            return None
        result = await self.session.execute(
            select(SupportQueue).where(
                SupportQueue.tenant_id == tenant_id,
                SupportQueue.name == str(queue_name),
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    def sanitize_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
        sanitized: dict[str, Any] = {}
        for key, value in metadata.items():
            key_text = str(key)
            if key_text in SENSITIVE_METADATA_KEYS:
                continue
            if any(fragment in key_text for fragment in ("secret", "token")):
                continue
            if isinstance(value, (str, int, float, bool)) or value is None:
                sanitized[key_text] = value
            elif isinstance(value, uuid.UUID):
                sanitized[key_text] = str(value)
            elif isinstance(value, datetime):
                sanitized[key_text] = value.isoformat()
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
    def _priority_from_escalation(value: object) -> str:
        if value == "urgent":
            return "urgent"
        if value == "high":
            return "high"
        return "normal"

    @staticmethod
    def _assignment_title(notification_type: str) -> str:
        if notification_type == "capacity_override":
            return "Capacity override used"
        return "Ticket assigned"

    @staticmethod
    def _validate_notification_fields(
        *,
        notification_type: str,
        category: str,
        priority: str,
    ) -> None:
        if notification_type not in NOTIFICATION_TYPES:
            raise ResourceConflictError("Invalid notification type.")
        if category not in CATEGORIES:
            raise ResourceConflictError("Invalid notification category.")
        if priority not in PRIORITIES:
            raise ResourceConflictError("Invalid notification priority.")
