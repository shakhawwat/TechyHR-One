from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.authorization import authorization_exception
from app.models.action_execution import ActionExecution, ActionExecutionStatus
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.conversation import (
    Conversation,
    ConversationOwnerType,
    ConversationRuntimeState,
)
from app.models.customer import Customer
from app.models.knowledge_document import KnowledgeDocument, KnowledgeDocumentStatus
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.models.notification import Notification
from app.models.subscription import Subscription
from app.models.support_channel import SupportChannel, SupportChannelStatus
from app.models.support_queue import QueueAIHandlingMode, SupportQueue
from app.models.tenant import Tenant, TenantMembershipRole
from app.models.ticket import Ticket, TicketPriority, TicketStatus
from app.models.ticket_assignment import TicketAssignment
from app.models.user import User
from app.schemas.dashboard import (
    CommandCenterRead,
    ConversationAICapabilitiesRead,
    ConversationAIWorkspaceRead,
    ConversationApprovalCardRead,
    ConversationLatestExecutionRead,
    ConversationOwnershipRead,
    ConversationWorkspaceRead,
    DashboardAIPerformanceRead,
    DashboardActivityRead,
    DashboardAttentionItemRead,
    DashboardOperationsRead,
    DashboardPeriodRead,
    DashboardQueueRead,
    DashboardWorkspaceRead,
    InboxItemRead,
    InboxListRead,
    SupervisorAIRead,
    SupervisorApprovalsRead,
    SupervisorDashboardRead,
    SupervisorHandoffsRead,
    SupervisorSLARead,
    SupervisorWorkloadRead,
)
from app.services.action_execution import ActionExecutionService
from app.services.pagination import normalize_pagination, total_pages
from app.services.workspace import WorkspaceService
from app.services.workforce_analytics import WorkforceAnalyticsService


AssignedUser = aliased(User)


class DashboardQueryService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def command_center(
        self,
        *,
        tenant: Tenant,
        start_at: datetime | None,
        end_at: datetime | None,
    ) -> CommandCenterRead:
        start, end = self._window(start_at, end_at)
        operations = await self._operations(tenant_id=tenant.id, start=start, end=end)
        ai_ops = await ActionExecutionService(self.session).ai_operations(
            tenant_id=tenant.id,
            start_at=start,
            end_at=end,
        )
        queues = await self.queue_summaries(tenant_id=tenant.id)
        activity = await ActionExecutionService(self.session).activity(
            tenant_id=tenant.id,
            limit=10,
        )
        attention = await self.attention(
            tenant=tenant,
            operations=operations,
            start=start,
            end=end,
        )
        return CommandCenterRead(
            workspace=await self._workspace(tenant),
            operations=operations,
            ai_performance=DashboardAIPerformanceRead(
                autonomous_resolution_rate=ai_ops.autonomous_resolution_rate,
                handoff_rate=ai_ops.handoff_rate,
                policy_blocked=ai_ops.policy_blocked,
                execution_failures=ai_ops.execution_failures,
            ),
            queues=queues,
            recent_activity=[
                DashboardActivityRead(**item.model_dump())
                for item in activity.items
            ],
            attention=attention,
            period=DashboardPeriodRead(start_at=start, end_at=end),
        )

    async def supervisor_dashboard(
        self,
        *,
        tenant: Tenant,
        start_at: datetime | None,
        end_at: datetime | None,
    ) -> SupervisorDashboardRead:
        start, end = self._window(start_at, end_at)
        operations = await self._operations(tenant_id=tenant.id, start=start, end=end)
        queue_metrics = await WorkforceAnalyticsService(self.session).queue_metrics(
            tenant_id=tenant.id,
        )
        queues = await self.queue_summaries(tenant_id=tenant.id)
        active_agents = sum(
            1
            for queue in queue_metrics["queues"]
            if (queue.get("available_agents") or 0) + (queue.get("busy_agents") or 0)
        )
        available_agents = sum(
            int(queue.get("available_agents") or 0)
            for queue in queue_metrics["queues"]
        )
        approvals_waiting = await self._pending_approvals(tenant_id=tenant.id)
        urgent_approvals = await self._pending_approvals(
            tenant_id=tenant.id,
            urgent_only=True,
        )
        execution_counts = await self._execution_counts(
            tenant_id=tenant.id,
            start=start,
            end=end,
        )
        attention = await self.attention(
            tenant=tenant,
            operations=operations,
            start=start,
            end=end,
        )
        return SupervisorDashboardRead(
            workload=SupervisorWorkloadRead(
                active_agents=active_agents,
                available_agents=available_agents,
                active_conversations=operations.open_conversations,
            ),
            approvals=SupervisorApprovalsRead(
                waiting=approvals_waiting,
                urgent=urgent_approvals,
            ),
            sla=SupervisorSLARead(
                at_risk=operations.sla_risks,
                breached=await self._sla_count(
                    tenant_id=tenant.id,
                    notification_type="sla_breached",
                    start=start,
                    end=end,
                ),
            ),
            handoffs=SupervisorHandoffsRead(pending=operations.handoff_pending),
            ai=SupervisorAIRead(
                handling_now=operations.ai_handling_now,
                blocked=execution_counts["blocked"],
                failures=execution_counts["failed"],
            ),
            queues=queues,
            attention=attention,
            period=DashboardPeriodRead(start_at=start, end_at=end),
        )

    async def inbox(
        self,
        *,
        tenant_id: uuid.UUID,
        current_user: User,
        current_role: TenantMembershipRole,
        page: int,
        page_size: int,
        assigned_to_me: bool | None = None,
        unassigned: bool | None = None,
        owner_type: ConversationOwnerType | None = None,
        runtime_state: ConversationRuntimeState | None = None,
        waiting_approval: bool | None = None,
        handoff_pending: bool | None = None,
        waiting_customer: bool | None = None,
        sla_risk: bool | None = None,
        queue_id: uuid.UUID | None = None,
        channel_id: uuid.UUID | None = None,
        priority: TicketPriority | None = None,
        status: TicketStatus | None = None,
    ) -> InboxListRead:
        page, page_size = normalize_pagination(page, page_size)
        active_assignment = self._active_assignment_subquery()
        latest_message = self._latest_message_subquery()
        base = (
            select(Conversation.id)
            .join(Ticket, Ticket.id == Conversation.ticket_id)
            .join(Customer, Customer.id == Ticket.customer_id)
            .join(User, User.id == Customer.user_id)
            .outerjoin(active_assignment, active_assignment.c.ticket_id == Ticket.id)
            .where(Ticket.tenant_id == tenant_id)
        )
        if current_role == TenantMembershipRole.SUPPORT_AGENT:
            base = base.where(Ticket.assigned_to_id == current_user.id)
        filters = self._inbox_filters(
            active_assignment=active_assignment,
            assigned_to_me=assigned_to_me,
            current_user_id=current_user.id,
            unassigned=unassigned,
            owner_type=owner_type,
            runtime_state=runtime_state,
            waiting_approval=waiting_approval,
            handoff_pending=handoff_pending,
            waiting_customer=waiting_customer,
            sla_risk=sla_risk,
            queue_id=queue_id,
            channel_id=channel_id,
            priority=priority,
            status=status,
        )
        if filters:
            base = base.where(and_(*filters))
        total = int(
            (
                await self.session.execute(
                    select(func.count()).select_from(base.subquery())
                )
            ).scalar_one()
            or 0
        )
        ids = [
            row[0]
            for row in (
                await self.session.execute(
                    base.order_by(
                        func.coalesce(
                            Conversation.last_message_at,
                            Conversation.updated_at,
                        ).desc(),
                        Conversation.id.desc(),
                    )
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        ]
        if not ids:
            return InboxListRead(
                items=[],
                total=total,
                page=page,
                page_size=page_size,
                total_pages=total_pages(total, page_size),
            )
        rows = (
            await self.session.execute(
                select(
                    Conversation.id.label("conversation_id"),
                    Conversation.ticket_id,
                    Conversation.owner_type,
                    Conversation.runtime_state,
                    Conversation.channel,
                    Conversation.support_channel_id,
                    Conversation.handoff_reason,
                    Conversation.updated_at.label("conversation_updated_at"),
                    SupportChannel.name.label("support_channel_name"),
                    Ticket.ticket_number,
                    Ticket.customer_id,
                    Ticket.priority,
                    Ticket.status,
                    Ticket.assigned_to_id.label("assigned_agent_id"),
                    Ticket.updated_at.label("ticket_updated_at"),
                    Ticket.sla_due_at,
                    User.full_name.label("customer_name"),
                    User.email.label("customer_email"),
                    AssignedUser.full_name.label("assigned_agent_name"),
                    active_assignment.c.queue_id,
                    active_assignment.c.queue_name,
                    latest_message.c.created_at.label("latest_message_timestamp"),
                    latest_message.c.content.label("latest_message_preview"),
                    latest_message.c.sender_type.label("latest_sender_type"),
                )
                .join(Ticket, Ticket.id == Conversation.ticket_id)
                .join(Customer, Customer.id == Ticket.customer_id)
                .join(User, User.id == Customer.user_id)
                .outerjoin(AssignedUser, AssignedUser.id == Ticket.assigned_to_id)
                .outerjoin(active_assignment, active_assignment.c.ticket_id == Ticket.id)
                .outerjoin(SupportChannel, SupportChannel.id == Conversation.support_channel_id)
                .outerjoin(latest_message, latest_message.c.conversation_id == Conversation.id)
                .where(Conversation.id.in_(ids))
                .order_by(
                    func.coalesce(
                        Conversation.last_message_at,
                        Conversation.updated_at,
                    ).desc(),
                    Conversation.id.desc(),
                )
            )
        ).all()
        now = datetime.now(UTC)
        return InboxListRead(
            items=[self._inbox_item(row, now=now) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages(total, page_size),
        )

    async def conversation_workspace(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant_id: uuid.UUID,
        current_user: User,
        current_role: TenantMembershipRole,
    ) -> ConversationWorkspaceRead:
        row = (
            await self.session.execute(
                select(Conversation, Ticket, User)
                .join(Ticket, Ticket.id == Conversation.ticket_id)
                .join(Customer, Customer.id == Ticket.customer_id)
                .join(User, User.id == Customer.user_id)
                .where(
                    Conversation.id == conversation_id,
                    Ticket.tenant_id == tenant_id,
                )
            )
        ).one_or_none()
        if row is None:
            raise authorization_exception("Conversation not found.")
        conversation, ticket, customer_user = row
        if (
            current_role == TenantMembershipRole.SUPPORT_AGENT
            and ticket.assigned_to_id != current_user.id
        ):
            raise authorization_exception(
                "Support agents can open only assigned conversations."
            )
        workspace = await WorkspaceService(self.session).build_workspace(
            ticket.id,
            current_user,
            current_role,
        )
        latest_execution = await self._latest_execution(conversation_id=conversation.id)
        approvals = await self._approval_cards(
            tenant_id=tenant_id,
            ticket_id=ticket.id,
            customer_name=customer_user.full_name,
            can_review=current_role
            in {
                TenantMembershipRole.SUPERVISOR,
                TenantMembershipRole.ADMINISTRATOR,
            },
        )
        activity = await ActionExecutionService(self.session).activity(
            tenant_id=tenant_id,
            limit=10,
        )
        return ConversationWorkspaceRead(
            workspace=workspace,
            ownership=ConversationOwnershipRead(
                type=conversation.owner_type.value,
                agent_id=conversation.owner_user_id,
                agent_name=workspace.conversation.owner.display_label
                if workspace.conversation is not None
                and workspace.conversation.owner is not None
                else None,
                runtime_state=conversation.runtime_state.value,
                changed_at=conversation.ownership_changed_at,
            ),
            ai=ConversationAIWorkspaceRead(
                available=workspace.conversation.ai_assistance_available
                if workspace.conversation is not None
                else False,
                working=conversation.runtime_state
                == ConversationRuntimeState.AI_WORKING,
                summary=(
                    workspace.ai_context.draft_response
                    or ticket.internal_ai_summary
                    or ticket.summary
                ),
                current_goal=self._current_goal(latest_execution),
                activity=[
                    DashboardActivityRead(**item.model_dump())
                    for item in activity.items
                    if item.conversation_id == conversation.id
                ],
                latest_execution=latest_execution,
                capabilities=self._capabilities(
                    tenant_ai_enabled=True,
                    current_role=current_role,
                    conversation=conversation,
                ),
            ),
            approvals=approvals,
        )

    async def queue_summaries(
        self,
        *,
        tenant_id: uuid.UUID,
    ) -> list[DashboardQueueRead]:
        queues = (
            await self.session.execute(
                select(SupportQueue)
                .where(SupportQueue.tenant_id == tenant_id)
                .order_by(SupportQueue.name)
            )
        ).scalars().all()
        if not queues:
            return []
        queue_ids = [queue.id for queue in queues]
        counts = await self._queue_conversation_counts(queue_ids=queue_ids)
        approvals = await self._queue_approval_counts(queue_ids=queue_ids)
        sla = await self._queue_sla_counts(queue_ids=queue_ids)
        workforce = await WorkforceAnalyticsService(self.session).queue_metrics(
            tenant_id=tenant_id,
        )
        workforce_by_queue = {
            row["queue_id"]: row
            for row in workforce["queues"]
        }
        return [
            DashboardQueueRead(
                queue_id=queue.id,
                queue_name=queue.name,
                display_name=queue.display_name,
                active=counts.get(queue.id, {}).get("active", 0),
                ai=counts.get(queue.id, {}).get("ai", 0),
                human=counts.get(queue.id, {}).get("human", 0),
                waiting_approval=approvals.get(queue.id, 0),
                sla_risks=sla.get(queue.id, 0),
                ai_handling_mode=queue.ai_handling_mode.value,
                ai_enabled=queue.ai_handling_mode == QueueAIHandlingMode.AI_ALLOWED,
                active_assignments=int(
                    workforce_by_queue.get(queue.id, {}).get("active_assignments")
                    or 0
                ),
                available_agents=int(
                    workforce_by_queue.get(queue.id, {}).get("available_agents") or 0
                ),
                busy_agents=int(
                    workforce_by_queue.get(queue.id, {}).get("busy_agents") or 0
                ),
                capacity_total=int(
                    workforce_by_queue.get(queue.id, {}).get("capacity_total") or 0
                ),
                capacity_used=int(
                    workforce_by_queue.get(queue.id, {}).get("capacity_used") or 0
                ),
                capacity_remaining=int(
                    workforce_by_queue.get(queue.id, {}).get("capacity_remaining")
                    or 0
                ),
            )
            for queue in queues
        ]

    async def attention(
        self,
        *,
        tenant: Tenant,
        operations: DashboardOperationsRead,
        start: datetime,
        end: datetime,
    ) -> list[DashboardAttentionItemRead]:
        failed = (
            await self._execution_counts(
                tenant_id=tenant.id,
                start=start,
                end=end,
            )
        )["failed"]
        channel_errors = await self._channel_errors(tenant_id=tenant.id)
        knowledge_ready = await self._knowledge_ready(tenant_id=tenant.id)
        subscription_issue = await self._subscription_issue(tenant_id=tenant.id)
        raw = [
            ("approval", "high", "Approvals waiting", operations.waiting_approval, "open_approvals"),
            ("sla", "high", "SLA risks", operations.sla_risks, "open_sla_risks"),
            ("handoff", "medium", "Handoffs pending", operations.handoff_pending, "open_handoffs"),
            ("ai_failure", "medium", "AI execution failures", failed, "open_ai_failures"),
            ("channel", "medium", "Channel connection errors", channel_errors, "open_channels"),
            ("knowledge", "medium", "Knowledge setup incomplete", 0 if knowledge_ready else 1, "open_knowledge"),
            ("ai_disabled", "high", "AI is disabled", 0 if tenant.ai_enabled else 1, "open_ai_settings"),
            ("subscription", "high", "Subscription needs attention", 1 if subscription_issue else 0, "open_billing"),
        ]
        severity_rank = {"high": 3, "medium": 2, "low": 1}
        items = [
            DashboardAttentionItemRead(
                type=item_type,
                severity=severity,
                title=title,
                count=count,
                action_key=action_key,
            )
            for item_type, severity, title, count, action_key in raw
            if count > 0
        ]
        return sorted(
            items,
            key=lambda item: (severity_rank.get(item.severity, 0), item.count),
            reverse=True,
        )

    async def _workspace(self, tenant: Tenant) -> DashboardWorkspaceRead:
        subscription = (
            await self.session.execute(
                select(Subscription).where(Subscription.tenant_id == tenant.id)
            )
        ).scalar_one_or_none()
        trial_days_remaining = None
        if subscription is not None and subscription.trial_ends_at is not None:
            trial_days_remaining = max(
                (subscription.trial_ends_at.date() - datetime.now(UTC).date()).days,
                0,
            )
        return DashboardWorkspaceRead(
            name=tenant.name,
            plan=subscription.plan.value if subscription is not None else None,
            subscription_status=(
                subscription.status.value if subscription is not None else None
            ),
            trial_days_remaining=trial_days_remaining,
            launched=tenant.ai_enabled,
            ai_enabled=tenant.ai_enabled,
        )

    async def _operations(
        self,
        *,
        tenant_id: uuid.UUID,
        start: datetime,
        end: datetime,
    ) -> DashboardOperationsRead:
        conversation_counts = (
            await self.session.execute(
                select(
                    func.count(Conversation.id).label("open_conversations"),
                    func.count(Conversation.id)
                    .filter(Conversation.owner_type == ConversationOwnerType.AI)
                    .label("ai"),
                    func.count(Conversation.id)
                    .filter(Conversation.owner_type == ConversationOwnerType.HUMAN)
                    .label("human"),
                    func.count(Conversation.id)
                    .filter(
                        Conversation.runtime_state
                        == ConversationRuntimeState.WAITING_CUSTOMER
                    )
                    .label("waiting_customer"),
                    func.count(Conversation.id)
                    .filter(
                        Conversation.runtime_state
                        == ConversationRuntimeState.WAITING_APPROVAL
                    )
                    .label("waiting_approval"),
                    func.count(Conversation.id)
                    .filter(
                        Conversation.runtime_state
                        == ConversationRuntimeState.HANDOFF_PENDING
                    )
                    .label("handoff_pending"),
                )
                .join(Ticket, Ticket.id == Conversation.ticket_id)
                .where(
                    Ticket.tenant_id == tenant_id,
                    Conversation.status == "active",
                    Ticket.status.notin_(
                        {TicketStatus.RESOLVED, TicketStatus.CLOSED}
                    ),
                )
            )
        ).one()
        return DashboardOperationsRead(
            open_conversations=int(conversation_counts.open_conversations or 0),
            ai_handling_now=int(conversation_counts.ai or 0),
            human_handling_now=int(conversation_counts.human or 0),
            waiting_customer=int(conversation_counts.waiting_customer or 0),
            waiting_approval=int(conversation_counts.waiting_approval or 0),
            handoff_pending=int(conversation_counts.handoff_pending or 0),
            sla_risks=await self._sla_count(
                tenant_id=tenant_id,
                notification_type=None,
                start=start,
                end=end,
            ),
        )

    async def _execution_counts(
        self,
        *,
        tenant_id: uuid.UUID,
        start: datetime,
        end: datetime,
    ) -> dict[str, int]:
        row = (
            await self.session.execute(
                select(
                    func.count(ActionExecution.id)
                    .filter(ActionExecution.status == ActionExecutionStatus.BLOCKED)
                    .label("blocked"),
                    func.count(ActionExecution.id)
                    .filter(ActionExecution.status == ActionExecutionStatus.FAILED)
                    .label("failed"),
                ).where(
                    ActionExecution.tenant_id == tenant_id,
                    ActionExecution.created_at >= start,
                    ActionExecution.created_at <= end,
                )
            )
        ).one()
        return {"blocked": int(row.blocked or 0), "failed": int(row.failed or 0)}

    async def _pending_approvals(
        self,
        *,
        tenant_id: uuid.UUID,
        urgent_only: bool = False,
    ) -> int:
        from app.models.agent_run import AgentRun

        filters = [
            ApprovalRequest.status == ApprovalStatus.PENDING,
            AgentRun.ticket_id == Ticket.id,
            Ticket.tenant_id == tenant_id,
        ]
        if urgent_only:
            filters.append(Ticket.priority.in_({TicketPriority.HIGH, TicketPriority.URGENT}))
        return int(
            (
                await self.session.execute(
                    select(func.count(ApprovalRequest.id))
                    .join(AgentRun, AgentRun.id == ApprovalRequest.agent_run_id)
                    .join(Ticket, Ticket.id == AgentRun.ticket_id)
                    .where(*filters)
                )
            ).scalar_one()
            or 0
        )

    async def _sla_count(
        self,
        *,
        tenant_id: uuid.UUID,
        notification_type: str | None,
        start: datetime,
        end: datetime,
    ) -> int:
        filters = [
            Notification.created_at >= start,
            Notification.created_at <= end,
            Notification.notification_type.in_({"sla_warning", "sla_breached"}),
            Ticket.tenant_id == tenant_id,
        ]
        if notification_type is not None:
            filters.append(Notification.notification_type == notification_type)
        return int(
            (
                await self.session.execute(
                    select(func.count(Notification.id))
                    .join(Ticket, Ticket.id == Notification.ticket_id)
                    .where(*filters)
                )
            ).scalar_one()
            or 0
        )

    async def _queue_conversation_counts(
        self,
        *,
        queue_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, dict[str, int]]:
        active_assignment = self._active_assignment_subquery()
        rows = (
            await self.session.execute(
                select(
                    active_assignment.c.queue_id,
                    func.count(Conversation.id).label("active"),
                    func.count(Conversation.id)
                    .filter(Conversation.owner_type == ConversationOwnerType.AI)
                    .label("ai"),
                    func.count(Conversation.id)
                    .filter(Conversation.owner_type == ConversationOwnerType.HUMAN)
                    .label("human"),
                )
                .join(Ticket, Ticket.id == Conversation.ticket_id)
                .join(active_assignment, active_assignment.c.ticket_id == Ticket.id)
                .where(
                    active_assignment.c.queue_id.in_(queue_ids),
                    Conversation.status == "active",
                    Ticket.status.notin_({TicketStatus.RESOLVED, TicketStatus.CLOSED}),
                )
                .group_by(active_assignment.c.queue_id)
            )
        ).all()
        return {
            row.queue_id: {
                "active": int(row.active or 0),
                "ai": int(row.ai or 0),
                "human": int(row.human or 0),
            }
            for row in rows
        }

    async def _queue_approval_counts(
        self,
        *,
        queue_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, int]:
        from app.models.agent_run import AgentRun

        active_assignment = self._active_assignment_subquery()
        rows = (
            await self.session.execute(
                select(active_assignment.c.queue_id, func.count(ApprovalRequest.id))
                .join(AgentRun, AgentRun.id == ApprovalRequest.agent_run_id)
                .join(Ticket, Ticket.id == AgentRun.ticket_id)
                .join(active_assignment, active_assignment.c.ticket_id == Ticket.id)
                .where(
                    active_assignment.c.queue_id.in_(queue_ids),
                    ApprovalRequest.status == ApprovalStatus.PENDING,
                )
                .group_by(active_assignment.c.queue_id)
            )
        ).all()
        return {queue_id: int(count or 0) for queue_id, count in rows}

    async def _queue_sla_counts(
        self,
        *,
        queue_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, int]:
        rows = (
            await self.session.execute(
                select(Notification.queue_id, func.count(Notification.id))
                .where(
                    Notification.queue_id.in_(queue_ids),
                    Notification.notification_type.in_({"sla_warning", "sla_breached"}),
                )
                .group_by(Notification.queue_id)
            )
        ).all()
        return {queue_id: int(count or 0) for queue_id, count in rows}

    async def _channel_errors(self, *, tenant_id: uuid.UUID) -> int:
        return int(
            (
                await self.session.execute(
                    select(func.count(SupportChannel.id)).where(
                        SupportChannel.tenant_id == tenant_id,
                        SupportChannel.status == SupportChannelStatus.ERROR,
                    )
                )
            ).scalar_one()
            or 0
        )

    async def _knowledge_ready(self, *, tenant_id: uuid.UUID) -> bool:
        count = int(
            (
                await self.session.execute(
                    select(func.count(KnowledgeDocument.id)).where(
                        KnowledgeDocument.tenant_id == tenant_id,
                        KnowledgeDocument.status == KnowledgeDocumentStatus.ACTIVE,
                    )
                )
            ).scalar_one()
            or 0
        )
        return count > 0

    async def _subscription_issue(self, *, tenant_id: uuid.UUID) -> bool:
        subscription = (
            await self.session.execute(
                select(Subscription).where(Subscription.tenant_id == tenant_id)
            )
        ).scalar_one_or_none()
        return subscription is not None and subscription.status.value in {
            "past_due",
            "canceled",
            "suspended",
        }

    async def _latest_execution(
        self,
        *,
        conversation_id: uuid.UUID,
    ) -> ConversationLatestExecutionRead | None:
        execution = (
            await self.session.execute(
                select(ActionExecution)
                .where(ActionExecution.conversation_id == conversation_id)
                .order_by(ActionExecution.updated_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if execution is None:
            return None
        return ConversationLatestExecutionRead(
            id=execution.id,
            tool_name=execution.tool_name,
            action_type=execution.action_type,
            status=execution.status.value,
            safe_summary=(
                dict(execution.result_snapshot or {}).get("safe_summary")
                or execution.last_error_message_safe
            ),
            approval_request_id=execution.approval_request_id,
            updated_at=execution.updated_at,
        )

    async def _approval_cards(
        self,
        *,
        tenant_id: uuid.UUID,
        ticket_id: uuid.UUID,
        customer_name: str | None,
        can_review: bool,
    ) -> list[ConversationApprovalCardRead]:
        from app.models.agent_run import AgentRun

        rows = (
            await self.session.execute(
                select(ApprovalRequest, AgentRun)
                .join(AgentRun, AgentRun.id == ApprovalRequest.agent_run_id)
                .join(Ticket, Ticket.id == AgentRun.ticket_id)
                .where(
                    AgentRun.ticket_id == ticket_id,
                    Ticket.tenant_id == tenant_id,
                    ApprovalRequest.status == ApprovalStatus.PENDING,
                )
                .order_by(ApprovalRequest.created_at.desc())
            )
        ).all()
        cards = []
        for approval, run in rows:
            metadata = dict(approval.approval_metadata or {})
            cards.append(
                ConversationApprovalCardRead(
                    id=approval.id,
                    type=metadata.get("action_type"),
                    requested_action=metadata.get("tool_name"),
                    customer=customer_name,
                    ticket_id=run.ticket_id,
                    ai_summary=metadata.get("safe_summary") or approval.reason,
                    requested_at=approval.created_at,
                    risk_context=metadata.get("risk_context"),
                    can_approve=can_review,
                    can_reject=can_review,
                )
            )
        return cards

    @staticmethod
    def _current_goal(
        latest_execution: ConversationLatestExecutionRead | None,
    ) -> str | None:
        if latest_execution is None:
            return None
        return latest_execution.action_type.replace("_", " ").title()

    @staticmethod
    def _capabilities(
        *,
        tenant_ai_enabled: bool,
        current_role: TenantMembershipRole,
        conversation: Conversation,
    ) -> ConversationAICapabilitiesRead:
        staff_can_mutate = current_role in {
            TenantMembershipRole.SUPPORT_AGENT,
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        }
        supervisor = current_role in {
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        }
        return ConversationAICapabilitiesRead(
            can_take_over=staff_can_mutate
            and conversation.owner_type != ConversationOwnerType.HUMAN,
            can_hand_back_to_ai=staff_can_mutate
            and tenant_ai_enabled
            and conversation.owner_type == ConversationOwnerType.HUMAN,
            can_ask_ai=staff_can_mutate and tenant_ai_enabled,
            can_draft=staff_can_mutate and tenant_ai_enabled,
            can_summarize=staff_can_mutate and tenant_ai_enabled,
            can_investigate=staff_can_mutate and tenant_ai_enabled,
            can_resolve=supervisor,
        )

    @staticmethod
    def _inbox_item(row: Any, *, now: datetime) -> InboxItemRead:
        preview = row.latest_message_preview
        if preview is not None:
            preview = preview[:160]
        sla_status = "none"
        if row.sla_due_at is not None:
            if row.status in {TicketStatus.RESOLVED, TicketStatus.CLOSED}:
                sla_status = "resolved"
            elif now >= row.sla_due_at:
                sla_status = "breached"
            elif now + timedelta(hours=1) >= row.sla_due_at:
                sla_status = "warning"
            else:
                sla_status = "healthy"
        return InboxItemRead(
            conversation_id=row.conversation_id,
            ticket_id=row.ticket_id,
            ticket_number=row.ticket_number,
            customer_id=row.customer_id,
            customer_name=row.customer_name,
            customer_email=row.customer_email,
            latest_message_preview=preview,
            latest_message_timestamp=row.latest_message_timestamp,
            unread=row.latest_sender_type == MessageSenderType.CUSTOMER,
            priority=row.priority.value,
            status=row.status.value,
            queue_id=row.queue_id,
            queue_name=row.queue_name,
            assigned_agent_id=row.assigned_agent_id,
            assigned_agent_name=row.assigned_agent_name,
            owner_type=row.owner_type.value,
            runtime_state=row.runtime_state.value,
            ai_activity_state=row.runtime_state.value
            if row.owner_type == ConversationOwnerType.AI
            else None,
            waiting_approval=row.runtime_state
            == ConversationRuntimeState.WAITING_APPROVAL,
            sla_status=sla_status,
            handoff_state=(
                row.handoff_reason
                if row.runtime_state == ConversationRuntimeState.HANDOFF_PENDING
                else None
            ),
            channel=row.channel.value,
            support_channel_id=row.support_channel_id,
            support_channel_name=row.support_channel_name,
            tags=[],
            updated_at=max(row.ticket_updated_at, row.conversation_updated_at),
        )

    @staticmethod
    def _inbox_filters(
        *,
        active_assignment,
        assigned_to_me: bool | None,
        current_user_id: uuid.UUID,
        unassigned: bool | None,
        owner_type: ConversationOwnerType | None,
        runtime_state: ConversationRuntimeState | None,
        waiting_approval: bool | None,
        handoff_pending: bool | None,
        waiting_customer: bool | None,
        sla_risk: bool | None,
        queue_id: uuid.UUID | None,
        channel_id: uuid.UUID | None,
        priority: TicketPriority | None,
        status: TicketStatus | None,
    ) -> list[Any]:
        filters: list[Any] = []
        if assigned_to_me:
            filters.append(Ticket.assigned_to_id == current_user_id)
        if unassigned:
            filters.append(Ticket.assigned_to_id.is_(None))
        if owner_type is not None:
            filters.append(Conversation.owner_type == owner_type)
        if runtime_state is not None:
            filters.append(Conversation.runtime_state == runtime_state)
        if waiting_approval is not None:
            filters.append(
                (Conversation.runtime_state == ConversationRuntimeState.WAITING_APPROVAL)
                == waiting_approval
            )
        if handoff_pending is not None:
            filters.append(
                (Conversation.runtime_state == ConversationRuntimeState.HANDOFF_PENDING)
                == handoff_pending
            )
        if waiting_customer is not None:
            filters.append(
                (Conversation.runtime_state == ConversationRuntimeState.WAITING_CUSTOMER)
                == waiting_customer
            )
        if sla_risk is not None:
            risk_filter = and_(
                Ticket.sla_due_at.is_not(None),
                Ticket.sla_due_at <= datetime.now(UTC) + timedelta(hours=1),
                Ticket.status.notin_({TicketStatus.RESOLVED, TicketStatus.CLOSED}),
            )
            filters.append(risk_filter if sla_risk else ~risk_filter)
        if queue_id is not None:
            filters.append(active_assignment.c.queue_id == queue_id)
        if channel_id is not None:
            filters.append(Conversation.support_channel_id == channel_id)
        if priority is not None:
            filters.append(Ticket.priority == priority)
        if status is not None:
            filters.append(Ticket.status == status)
        return filters

    @staticmethod
    def _active_assignment_subquery():
        return (
            select(
                TicketAssignment.ticket_id.label("ticket_id"),
                TicketAssignment.queue_id.label("queue_id"),
                SupportQueue.display_name.label("queue_name"),
            )
            .join(SupportQueue, SupportQueue.id == TicketAssignment.queue_id)
            .where(TicketAssignment.status == "active")
            .subquery()
        )

    @staticmethod
    def _latest_message_subquery():
        ranked = (
            select(
                Message.conversation_id,
                Message.created_at,
                Message.content,
                Message.sender_type,
                func.row_number()
                .over(
                    partition_by=Message.conversation_id,
                    order_by=(Message.created_at.desc(), Message.id.desc()),
                )
                .label("rank"),
            )
            .where(Message.visibility == MessageVisibility.CUSTOMER_VISIBLE)
            .subquery()
        )
        return (
            select(
                ranked.c.conversation_id,
                ranked.c.created_at,
                ranked.c.content,
                ranked.c.sender_type,
            )
            .where(ranked.c.rank == 1)
            .subquery()
        )

    @staticmethod
    def _window(
        start_at: datetime | None,
        end_at: datetime | None,
    ) -> tuple[datetime, datetime]:
        end = end_at or datetime.now(UTC)
        start = start_at or end - timedelta(days=30)
        return start, end
