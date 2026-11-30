from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.conversation import Conversation
from app.models.conversation_summary import ConversationSummary
from app.models.customer import Customer
from app.models.customer_support_memory import CustomerSupportMemory
from app.models.memory_generation_event import MemoryGenerationEvent
from app.models.notification import Notification
from app.models.notification_recipient import NotificationRecipient
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.ticket import Ticket, TicketStatus
from app.models.ticket_assignment import TicketAssignment
from app.models.ticket_lifecycle_event import TicketLifecycleEvent


class AnalyticsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def overview(
        self,
        *,
        tenant_id,
        start_at: datetime | None = None,
        end_at: datetime | None = None,
    ) -> dict[str, Any]:
        start_at, end_at = self._window(start_at, end_at)
        ticket_stats = (
            await self.session.execute(
                select(
                    func.count().label("total"),
                    func.count().filter(Ticket.status == TicketStatus.OPEN).label("open"),
                    func.count().filter(Ticket.status == TicketStatus.RESOLVED).label("resolved"),
                    func.count().filter(Ticket.status == TicketStatus.CLOSED).label("closed"),
                    func.count().filter(Ticket.reopened_at.is_not(None)).label("reopened"),
                    func.count().filter(
                        Ticket.status == TicketStatus.OPEN,
                        Ticket.assigned_to_id.is_(None),
                    ).label("unassigned_open"),
                    func.avg(
                        func.extract("epoch", Ticket.resolved_at - Ticket.created_at)
                    )
                    .filter(Ticket.resolved_at.is_not(None))
                    .label("average_resolution_seconds"),
                ).where(
                    Ticket.tenant_id == tenant_id,
                    Ticket.created_at >= start_at,
                    Ticket.created_at <= end_at,
                )
            )
        ).one()
        run_stats = (
            await self.session.execute(
                select(
                    func.count().label("total"),
                    func.count(distinct(AgentRun.ticket_id)).label("ticket_count"),
                    func.count().filter(AgentRun.status == AgentRunStatus.COMPLETED).label("completed"),
                    func.count().filter(AgentRun.status == AgentRunStatus.FAILED).label("failed"),
                    func.count().filter(AgentRun.requires_approval.is_(True)).label("requires_approval"),
                    func.count()
                    .filter(AgentRun.state_json["requires_human_handoff"].as_boolean().is_(True))
                    .label("handoffs"),
                    func.avg(
                        func.extract("epoch", AgentRun.completed_at - AgentRun.started_at)
                        * 1000
                    )
                    .filter(
                        AgentRun.started_at.is_not(None),
                        AgentRun.completed_at.is_not(None),
                    )
                    .label("average_latency_ms"),
                )
                .join(Ticket, AgentRun.ticket_id == Ticket.id)
                .where(
                    Ticket.tenant_id == tenant_id,
                    AgentRun.created_at >= start_at,
                    AgentRun.created_at <= end_at,
                )
            )
        ).one()
        approval_stats = (
            await self.session.execute(
                select(
                    func.count().label("total"),
                    func.count().filter(ApprovalRequest.status == ApprovalStatus.APPROVED).label("approved"),
                    func.count().filter(ApprovalRequest.status == ApprovalStatus.REJECTED).label("rejected"),
                )
                .join(AgentRun, ApprovalRequest.agent_run_id == AgentRun.id)
                .join(Ticket, AgentRun.ticket_id == Ticket.id)
                .where(
                    Ticket.tenant_id == tenant_id,
                    ApprovalRequest.created_at >= start_at,
                    ApprovalRequest.created_at <= end_at,
                )
            )
        ).one()
        notification_stats = (
            await self.session.execute(
                select(
                    func.count().filter(Notification.notification_type == "sla_warning").label("warnings"),
                    func.count().filter(Notification.notification_type == "sla_breached").label("breaches"),
                )
                .outerjoin(Ticket, Notification.ticket_id == Ticket.id)
                .outerjoin(SupportQueue, Notification.queue_id == SupportQueue.id)
                .where(
                    (Ticket.tenant_id == tenant_id)
                    | (SupportQueue.tenant_id == tenant_id),
                    Notification.created_at >= start_at,
                    Notification.created_at <= end_at,
                )
            )
        ).one()
        assignments = await self._active_assignments(tenant_id)
        total_runs = int(run_stats.total or 0)
        total_approvals = int(approval_stats.total or 0)
        handoffs = int(run_stats.handoffs or 0)
        sla_warning_count = int(notification_stats.warnings or 0)
        sla_breach_count = int(notification_stats.breaches or 0)
        return {
            "total_tickets": int(ticket_stats.total or 0),
            "open_tickets": int(ticket_stats.open or 0),
            "resolved_tickets": int(ticket_stats.resolved or 0),
            "closed_tickets": int(ticket_stats.closed or 0),
            "reopened_tickets": int(ticket_stats.reopened or 0),
            "ai_processed_tickets": int(run_stats.ticket_count or 0),
            "successful_agent_runs": int(run_stats.completed or 0),
            "failed_agent_runs": int(run_stats.failed or 0),
            "human_handoff_count": handoffs,
            "human_handoff_rate": self._rate(handoffs, total_runs),
            "approval_required_count": int(run_stats.requires_approval or 0),
            "approval_rate": self._rate(total_approvals, total_runs),
            "approval_approved_count": int(approval_stats.approved or 0),
            "approval_rejected_count": int(approval_stats.rejected or 0),
            "average_agent_run_latency_ms": self._rounded_float(run_stats.average_latency_ms),
            "average_resolution_time_seconds": self._rounded_float(ticket_stats.average_resolution_seconds),
            "sla_warning_count": sla_warning_count,
            "sla_breach_count": sla_breach_count,
            "sla_breach_rate": self._rate(sla_breach_count, sla_warning_count + sla_breach_count),
            "active_assignments": assignments,
            "unassigned_open_tickets": int(ticket_stats.unassigned_open or 0),
            "notification_failure_count": await self._notification_failure_count(
                tenant_id
            ),
        }

    async def ticket_metrics(self, **filters: Any) -> dict[str, Any]:
        tenant_id = filters["tenant_id"]
        start_at, end_at = self._window(filters.get("start_at"), filters.get("end_at"))
        now = datetime.now(timezone.utc)
        status_rows = await self._group_counts(
            Ticket.status, Ticket, start_at, end_at, tenant_id=tenant_id
        )
        category_rows = await self._group_counts(
            Ticket.category, Ticket, start_at, end_at, tenant_id=tenant_id
        )
        priority_rows = await self._group_counts(
            Ticket.priority, Ticket, start_at, end_at, tenant_id=tenant_id
        )
        aggregate = (
            await self.session.execute(
                select(
                    func.count().label("total"),
                    func.count(distinct(Ticket.customer_id)).label("unique_customers"),
                    func.count().filter(Ticket.reopened_at.is_not(None)).label("reopened"),
                    func.avg(
                        func.extract("epoch", Ticket.resolved_at - Ticket.created_at)
                    )
                    .filter(Ticket.resolved_at.is_not(None))
                    .label("average_resolution_seconds"),
                    func.count().filter(Ticket.status == TicketStatus.WAITING_FOR_APPROVAL).label("waiting_for_approval"),
                    func.count().filter(Ticket.status == TicketStatus.WAITING_FOR_CUSTOMER).label("waiting_for_customer"),
                    func.count().filter(
                        Ticket.status.notin_([TicketStatus.RESOLVED, TicketStatus.CLOSED]),
                        Ticket.created_at > now - timedelta(hours=1),
                    ).label("under_1_hour"),
                    func.count().filter(
                        Ticket.status.notin_([TicketStatus.RESOLVED, TicketStatus.CLOSED]),
                        Ticket.created_at <= now - timedelta(hours=1),
                        Ticket.created_at > now - timedelta(hours=4),
                    ).label("one_to_four_hours"),
                    func.count().filter(
                        Ticket.status.notin_([TicketStatus.RESOLVED, TicketStatus.CLOSED]),
                        Ticket.created_at <= now - timedelta(hours=4),
                        Ticket.created_at > now - timedelta(days=1),
                    ).label("four_to_twenty_four_hours"),
                    func.count().filter(
                        Ticket.status.notin_([TicketStatus.RESOLVED, TicketStatus.CLOSED]),
                        Ticket.created_at <= now - timedelta(days=1),
                        Ticket.created_at > now - timedelta(days=3),
                    ).label("one_to_three_days"),
                    func.count().filter(
                        Ticket.status.notin_([TicketStatus.RESOLVED, TicketStatus.CLOSED]),
                        Ticket.created_at <= now - timedelta(days=3),
                    ).label("over_3_days"),
                ).where(
                    Ticket.tenant_id == tenant_id,
                    Ticket.created_at >= start_at,
                    Ticket.created_at <= end_at,
                )
            )
        ).one()
        total = int(aggregate.total or 0)
        return {
            "by_status": status_rows,
            "by_category": category_rows,
            "by_priority": priority_rows,
            "creation_trend": [],
            "resolution_trend": [],
            "reopen_rate": self._rate(int(aggregate.reopened or 0), total),
            "average_resolution_time_seconds": self._rounded_float(aggregate.average_resolution_seconds),
            "unresolved_age_buckets": {
                "under_1_hour": int(aggregate.under_1_hour or 0),
                "1_to_4_hours": int(aggregate.one_to_four_hours or 0),
                "4_to_24_hours": int(aggregate.four_to_twenty_four_hours or 0),
                "1_to_3_days": int(aggregate.one_to_three_days or 0),
                "over_3_days": int(aggregate.over_3_days or 0),
            },
            "repeat_contact_indicators": total - int(aggregate.unique_customers or 0),
            "related_ticket_count": 0,
            "waiting_for_approval": int(aggregate.waiting_for_approval or 0),
            "waiting_for_customer": int(aggregate.waiting_for_customer or 0),
        }

    async def agent_run_metrics(self, **filters: Any) -> dict[str, Any]:
        tenant_id = filters["tenant_id"]
        start_at, end_at = self._window(filters.get("start_at"), filters.get("end_at"))
        latency_ms = func.extract("epoch", AgentRun.completed_at - AgentRun.started_at) * 1000
        aggregate = (
            await self.session.execute(
                select(
                    func.count().label("total"),
                    func.count().filter(AgentRun.status == AgentRunStatus.COMPLETED).label("completed"),
                    func.count().filter(AgentRun.status == AgentRunStatus.FAILED).label("failed"),
                    func.count().filter(AgentRun.status == AgentRunStatus.WAITING_FOR_APPROVAL).label("waiting_for_approval"),
                    func.count().filter(AgentRun.requires_approval.is_(True)).label("requires_approval"),
                    func.count()
                    .filter(AgentRun.state_json["draft_used_fallback"].as_boolean().is_(True))
                    .label("fallback"),
                    func.count()
                    .filter(AgentRun.state_json["requires_human_handoff"].as_boolean().is_(True))
                    .label("handoff"),
                    func.avg(latency_ms)
                    .filter(AgentRun.started_at.is_not(None), AgentRun.completed_at.is_not(None))
                    .label("average_latency_ms"),
                    func.percentile_cont(0.5)
                    .within_group(latency_ms)
                    .filter(AgentRun.started_at.is_not(None), AgentRun.completed_at.is_not(None))
                    .label("p50_latency_ms"),
                    func.percentile_cont(0.95)
                    .within_group(latency_ms)
                    .filter(AgentRun.started_at.is_not(None), AgentRun.completed_at.is_not(None))
                    .label("p95_latency_ms"),
                )
                .join(Ticket, AgentRun.ticket_id == Ticket.id)
                .where(
                    Ticket.tenant_id == tenant_id,
                    AgentRun.created_at >= start_at,
                    AgentRun.created_at <= end_at,
                )
            )
        ).one()
        step_counts_subquery = (
            select(AgentRun.id, func.count(AgentRun.id).label("step_count"))
            .select_from(AgentRun)
            .join(AgentRun.steps, isouter=True)
            .join(Ticket, AgentRun.ticket_id == Ticket.id)
            .where(
                Ticket.tenant_id == tenant_id,
                AgentRun.created_at >= start_at,
                AgentRun.created_at <= end_at,
            )
            .group_by(AgentRun.id)
            .subquery()
        )
        step_average = await self.session.scalar(
            select(func.avg(step_counts_subquery.c.step_count))
        )
        total = int(aggregate.total or 0)
        completed = int(aggregate.completed or 0)
        failed = int(aggregate.failed or 0)
        return {
            "total_runs": total,
            "completed_runs": completed,
            "failed_runs": failed,
            "waiting_for_approval_runs": int(aggregate.waiting_for_approval or 0),
            "success_rate": self._rate(completed, total),
            "failure_rate": self._rate(failed, total),
            "runs_by_intent": await self._group_counts(
                AgentRun.intent,
                AgentRun,
                start_at,
                end_at,
                tenant_id=tenant_id,
                null_label="unknown",
            ),
            "runs_by_risk_level": await self._group_counts(
                AgentRun.risk_level,
                AgentRun,
                start_at,
                end_at,
                tenant_id=tenant_id,
                null_label="unknown",
            ),
            "average_latency_ms": self._rounded_float(aggregate.average_latency_ms),
            "p50_latency_ms": self._rounded_int(aggregate.p50_latency_ms),
            "p95_latency_ms": self._rounded_int(aggregate.p95_latency_ms),
            "average_steps_per_run": self._rounded_float(step_average) or 0,
            "workflow_fallback_count": int(aggregate.fallback or 0),
            "retry_count": 0,
            "approval_requirement_rate": self._rate(int(aggregate.requires_approval or 0), total),
            "handoff_rate": self._rate(int(aggregate.handoff or 0), total),
        }

    async def approval_metrics(self, **filters: Any) -> dict[str, Any]:
        tenant_id = filters["tenant_id"]
        start_at, end_at = self._window(filters.get("start_at"), filters.get("end_at"))
        now = datetime.now(timezone.utc)
        aggregate = (
            await self.session.execute(
                select(
                    func.count().label("total"),
                    func.count().filter(ApprovalRequest.status == ApprovalStatus.PENDING).label("pending"),
                    func.count().filter(ApprovalRequest.status == ApprovalStatus.APPROVED).label("approved"),
                    func.count().filter(ApprovalRequest.status == ApprovalStatus.REJECTED).label("rejected"),
                    func.avg(
                        func.extract("epoch", ApprovalRequest.reviewed_at - ApprovalRequest.created_at)
                    )
                    .filter(ApprovalRequest.reviewed_at.is_not(None))
                    .label("average_review_seconds"),
                    func.max(
                        func.extract("epoch", now - ApprovalRequest.created_at)
                    )
                    .filter(ApprovalRequest.status == ApprovalStatus.PENDING)
                    .label("oldest_pending_seconds"),
                )
                .join(AgentRun, ApprovalRequest.agent_run_id == AgentRun.id)
                .join(Ticket, AgentRun.ticket_id == Ticket.id)
                .where(
                    Ticket.tenant_id == tenant_id,
                    ApprovalRequest.created_at >= start_at,
                    ApprovalRequest.created_at <= end_at,
                )
            )
        ).one()
        total = int(aggregate.total or 0)
        approved = int(aggregate.approved or 0)
        rejected = int(aggregate.rejected or 0)
        return {
            "created": total,
            "pending": int(aggregate.pending or 0),
            "approved": approved,
            "rejected": rejected,
            "approval_rate": self._rate(approved, total),
            "rejection_rate": self._rate(rejected, total),
            "average_review_time_seconds": self._rounded_float(aggregate.average_review_seconds),
            "oldest_pending_approval_age_seconds": self._rounded_float(aggregate.oldest_pending_seconds),
            "approvals_by_action_type": await self._json_group_counts(
                ApprovalRequest.approval_metadata["action_type"].astext,
                ApprovalRequest,
                start_at,
                end_at,
                tenant_id=tenant_id,
                null_label="unknown",
            ),
            "approvals_by_queue": await self._json_group_counts(
                ApprovalRequest.approval_metadata["escalation_queue"].astext,
                ApprovalRequest,
                start_at,
                end_at,
                tenant_id=tenant_id,
                null_label="none",
            ),
            "approvals_by_risk_level": await self._json_group_counts(
                ApprovalRequest.approval_metadata["risk_level"].astext,
                ApprovalRequest,
                start_at,
                end_at,
                tenant_id=tenant_id,
                null_label="unknown",
            ),
            "re_review_conflict_count": 0,
        }

    async def sla_metrics(self, **filters: Any) -> dict[str, Any]:
        tenant_id = filters["tenant_id"]
        start_at, end_at = self._window(filters.get("start_at"), filters.get("end_at"))
        aggregate = (
            await self.session.execute(
                select(
                    func.count().filter(Notification.notification_type == "sla_warning").label("warnings"),
                    func.count().filter(Notification.notification_type == "sla_breached").label("breaches"),
                )
                .outerjoin(Ticket, Notification.ticket_id == Ticket.id)
                .outerjoin(SupportQueue, Notification.queue_id == SupportQueue.id)
                .where(
                    (Ticket.tenant_id == tenant_id)
                    | (SupportQueue.tenant_id == tenant_id),
                    Notification.created_at >= start_at,
                    Notification.created_at <= end_at,
                )
            )
        ).one()
        warnings = int(aggregate.warnings or 0)
        breaches = int(aggregate.breaches or 0)
        return {
            "cases_with_sla": warnings + breaches,
            "warnings": warnings,
            "breaches": breaches,
            "breach_rate": self._rate(breaches, warnings + breaches),
            "breaches_by_queue": await self._notification_group_counts(
                Notification.queue_id,
                start_at,
                end_at,
                "none",
                tenant_id=tenant_id,
            ),
            "breaches_by_priority": await self._notification_group_counts(
                Notification.priority,
                start_at,
                end_at,
                "none",
                tenant_id=tenant_id,
            ),
            "active_at_risk_tickets": warnings,
        }

    async def queue_metrics(self, **filters: Any) -> dict[str, Any]:
        tenant_id = filters["tenant_id"]
        queues = list(
            (
                await self.session.execute(
                    select(SupportQueue).where(SupportQueue.tenant_id == tenant_id)
                )
            )
            .scalars()
            .all()
        )
        data = []
        for queue in queues:
            active = len(
                (
                    await self.session.execute(
                        select(TicketAssignment).where(
                            TicketAssignment.queue_id == queue.id,
                            TicketAssignment.status == "active",
                        )
                    )
                )
                .scalars()
                .all()
            )
            data.append(
                {
                    "queue_id": str(queue.id),
                    "queue_name": queue.name,
                    "active_assignments": active,
                    "unassigned_waiting": None,
                    "available_agents": None,
                    "busy_agents": None,
                    "capacity_total": queue.max_active_assignments_per_agent,
                    "capacity_used": active,
                    "capacity_remaining": max((queue.max_active_assignments_per_agent or 0) - active, 0),
                    "average_ticket_age": None,
                    "sla_breach_count": 0,
                    "approval_backlog": 0,
                }
            )
        return {"queues": data}

    async def agent_metrics(self, **filters: Any) -> dict[str, Any]:
        tenant_id = filters["tenant_id"]
        profiles = list(
            (
                await self.session.execute(
                    select(SupportAgentProfile).where(
                        SupportAgentProfile.tenant_id == tenant_id
                    )
                )
            )
            .scalars()
            .all()
        )
        agents = []
        for profile in profiles:
            active = len(
                (
                    await self.session.execute(
                        select(TicketAssignment).where(
                            TicketAssignment.agent_profile_id == profile.id,
                            TicketAssignment.status == "active",
                        )
                    )
                )
                .scalars()
                .all()
            )
            capacity = profile.max_active_assignments or 0
            agents.append(
                {
                    "agent_profile_id": str(profile.id),
                    "user_id": str(profile.user_id),
                    "active_assignments": active,
                    "resolved_ticket_count": 0,
                    "average_resolution_time": None,
                    "approval_actions": 0,
                    "current_capacity": capacity,
                    "remaining_capacity": max(capacity - active, 0),
                    "availability_status": profile.availability_status,
                    "oldest_assignment_age": None,
                }
            )
        return {"agents": agents}

    async def lifecycle_metrics(self, **filters: Any) -> dict[str, Any]:
        tenant_id = filters["tenant_id"]
        start_at, end_at = self._window(filters.get("start_at"), filters.get("end_at"))
        result = await self.session.execute(
            select(TicketLifecycleEvent)
            .join(Ticket, TicketLifecycleEvent.ticket_id == Ticket.id)
            .where(
                    Ticket.tenant_id == tenant_id,
                    TicketLifecycleEvent.created_at >= start_at,
                    TicketLifecycleEvent.created_at <= end_at,
                )
        )
        events = list(result.scalars().all())
        return {"events_by_type": dict(Counter(event.event_type for event in events))}

    async def safety_metrics(self, **filters: Any) -> dict[str, Any]:
        tenant_id = filters["tenant_id"]
        start_at, end_at = self._window(filters.get("start_at"), filters.get("end_at"))
        runs = await self._runs(start_at, end_at, tenant_id=tenant_id)
        memory_events = await self._memory_events(
            start_at, end_at, tenant_id=tenant_id
        )
        return {
            "unsafe_draft_validation_failures": sum(1 for run in runs if "draft" in str(run.error_message or "").lower()),
            "unsupported_execution_claim_detections": 0,
            "prohibited_memory_attempts": 0,
            "customer_authorization_failures": 0,
            "approval_bypass_attempts": 0,
            "invalid_lifecycle_transition_attempts": 0,
            "failed_assignment_attempts": 0,
            "duplicate_webhook_count": 0,
            "sensitive_data_redaction_count": sum(event.redactions_applied for event in memory_events),
            "workflow_errors_by_code": dict(
                Counter("agent_run_failed" for run in runs if run.error_message)
            ),
        }

    async def memory_metrics(self, **filters: Any) -> dict[str, Any]:
        tenant_id = filters["tenant_id"]
        start_at, end_at = self._window(filters.get("start_at"), filters.get("end_at"))
        summaries = list(
            (
                await self.session.execute(
                    select(ConversationSummary)
                    .join(
                        Conversation,
                        ConversationSummary.conversation_id == Conversation.id,
                    )
                    .join(Ticket, Conversation.ticket_id == Ticket.id)
                    .where(Ticket.tenant_id == tenant_id)
                )
            )
            .scalars()
            .all()
        )
        memories = list(
            (
                await self.session.execute(
                    select(CustomerSupportMemory)
                    .join(Customer, CustomerSupportMemory.customer_id == Customer.id)
                    .where(Customer.tenant_id == tenant_id)
                )
            )
            .scalars()
            .all()
        )
        events = await self._memory_events(start_at, end_at, tenant_id=tenant_id)
        now = datetime.now(timezone.utc)
        return {
            "summaries_generated": sum(1 for event in events if event.event_type == "conversation_summary_generated"),
            "summaries_refreshed": sum(1 for event in events if event.event_type == "conversation_summary_refreshed"),
            "summaries_invalidated": sum(1 for summary in summaries if summary.invalidated_at is not None),
            "active_memories": sum(1 for memory in memories if memory.invalidated_at is None and (memory.expires_at is None or memory.expires_at > now)),
            "expired_memories": sum(1 for memory in memories if memory.expires_at is not None and memory.expires_at <= now),
            "invalidated_memories": sum(1 for memory in memories if memory.invalidated_at is not None),
            "redactions_applied": sum(event.redactions_applied for event in events),
            "prohibited_memories_rejected": 0,
            "recurring_issue_memories": sum(1 for memory in memories if memory.memory_type == "recurring_issue"),
            "average_summary_message_count": self._average([summary.message_count for summary in summaries]),
            "memory_context_build_count": sum(1 for event in events if event.event_type == "memory_context_built"),
        }

    async def _tickets(
        self, start_at: datetime, end_at: datetime, *, tenant_id
    ) -> list[Ticket]:
        result = await self.session.execute(
            select(Ticket).where(
                Ticket.tenant_id == tenant_id,
                Ticket.created_at >= start_at,
                Ticket.created_at <= end_at,
            )
        )
        return list(result.scalars().all())

    async def _runs(
        self, start_at: datetime, end_at: datetime, *, tenant_id
    ) -> list[AgentRun]:
        result = await self.session.execute(
            select(AgentRun)
            .join(Ticket, AgentRun.ticket_id == Ticket.id)
            .options(selectinload(AgentRun.steps))
            .where(
                Ticket.tenant_id == tenant_id,
                AgentRun.created_at >= start_at,
                AgentRun.created_at <= end_at,
            )
        )
        return list(result.scalars().all())

    async def _approvals(
        self, start_at: datetime, end_at: datetime, *, tenant_id
    ) -> list[ApprovalRequest]:
        result = await self.session.execute(
            select(ApprovalRequest)
            .join(AgentRun, ApprovalRequest.agent_run_id == AgentRun.id)
            .join(Ticket, AgentRun.ticket_id == Ticket.id)
            .where(
                Ticket.tenant_id == tenant_id,
                ApprovalRequest.created_at >= start_at,
                ApprovalRequest.created_at <= end_at,
            )
        )
        return list(result.scalars().all())

    async def _notifications(
        self, start_at: datetime, end_at: datetime, *, tenant_id
    ) -> list[Notification]:
        result = await self.session.execute(
            select(Notification)
            .outerjoin(Ticket, Notification.ticket_id == Ticket.id)
            .outerjoin(SupportQueue, Notification.queue_id == SupportQueue.id)
            .where(
                (Ticket.tenant_id == tenant_id)
                | (SupportQueue.tenant_id == tenant_id),
                Notification.created_at >= start_at,
                Notification.created_at <= end_at,
            )
        )
        return list(result.scalars().all())

    async def _memory_events(
        self, start_at: datetime, end_at: datetime, *, tenant_id
    ) -> list[MemoryGenerationEvent]:
        result = await self.session.execute(
            select(MemoryGenerationEvent)
            .join(Customer, MemoryGenerationEvent.customer_id == Customer.id)
            .where(
                Customer.tenant_id == tenant_id,
                MemoryGenerationEvent.created_at >= start_at,
                MemoryGenerationEvent.created_at <= end_at,
            )
        )
        return list(result.scalars().all())

    async def _active_assignments(self, tenant_id) -> int:
        return int(
            await self.session.scalar(
                select(func.count())
                .select_from(TicketAssignment)
                .join(Ticket, TicketAssignment.ticket_id == Ticket.id)
                .where(
                    Ticket.tenant_id == tenant_id,
                    TicketAssignment.status == "active",
                )
            )
            or 0
        )

    async def _notification_failure_count(self, tenant_id) -> int:
        return int(
            await self.session.scalar(
                select(func.count())
                .select_from(NotificationRecipient)
                .join(NotificationRecipient.notification)
                .outerjoin(Ticket, Notification.ticket_id == Ticket.id)
                .outerjoin(SupportQueue, Notification.queue_id == SupportQueue.id)
                .where(
                    NotificationRecipient.delivery_status == "failed",
                    (Ticket.tenant_id == tenant_id)
                    | (SupportQueue.tenant_id == tenant_id),
                )
            )
            or 0
        )

    async def _group_counts(
        self,
        column,
        model,
        start_at: datetime,
        end_at: datetime,
        *,
        tenant_id,
        null_label: str | None = None,
    ) -> dict[str, int]:
        statement = (
            select(column, func.count())
            .select_from(model)
            .where(model.created_at >= start_at, model.created_at <= end_at)
        )
        statement = self._apply_tenant_scope(statement, model, tenant_id)
        rows = (
            await self.session.execute(
                statement.group_by(column)
            )
        ).all()
        return {
            self._group_key(value, null_label=null_label): int(count or 0)
            for value, count in rows
        }

    async def _json_group_counts(
        self,
        expression,
        model,
        start_at: datetime,
        end_at: datetime,
        *,
        tenant_id,
        null_label: str,
    ) -> dict[str, int]:
        statement = (
            select(expression, func.count())
            .select_from(model)
            .where(model.created_at >= start_at, model.created_at <= end_at)
        )
        statement = self._apply_tenant_scope(statement, model, tenant_id)
        rows = (
            await self.session.execute(
                statement.group_by(expression)
            )
        ).all()
        return {
            self._group_key(value, null_label=null_label): int(count or 0)
            for value, count in rows
        }

    async def _notification_group_counts(
        self,
        column,
        start_at: datetime,
        end_at: datetime,
        null_label: str,
        *,
        tenant_id,
    ) -> dict[str, int]:
        rows = (
            await self.session.execute(
                select(column, func.count())
                .select_from(Notification)
                .outerjoin(Ticket, Notification.ticket_id == Ticket.id)
                .outerjoin(SupportQueue, Notification.queue_id == SupportQueue.id)
                .where(
                    (Ticket.tenant_id == tenant_id)
                    | (SupportQueue.tenant_id == tenant_id),
                    Notification.created_at >= start_at,
                    Notification.created_at <= end_at,
                    Notification.notification_type == "sla_breached",
                )
                .group_by(column)
            )
        ).all()
        return {
            self._group_key(value, null_label=null_label): int(count or 0)
            for value, count in rows
        }

    @staticmethod
    def _apply_tenant_scope(statement, model, tenant_id):
        if model is Ticket:
            return statement.where(Ticket.tenant_id == tenant_id)
        if model is AgentRun:
            return statement.join(Ticket, AgentRun.ticket_id == Ticket.id).where(
                Ticket.tenant_id == tenant_id
            )
        if model is ApprovalRequest:
            return (
                statement.join(AgentRun, ApprovalRequest.agent_run_id == AgentRun.id)
                .join(Ticket, AgentRun.ticket_id == Ticket.id)
                .where(Ticket.tenant_id == tenant_id)
            )
        if model is MemoryGenerationEvent:
            return statement.join(
                Customer,
                MemoryGenerationEvent.customer_id == Customer.id,
            ).where(Customer.tenant_id == tenant_id)
        return statement

    def _window(
        self,
        start_at: datetime | None,
        end_at: datetime | None,
    ) -> tuple[datetime, datetime]:
        end = end_at or datetime.now(timezone.utc)
        start = start_at or end - timedelta(days=settings.analytics_default_window_days)
        return start, end

    @staticmethod
    def _rate(numerator: int, denominator: int) -> float:
        return 0.0 if denominator == 0 else round(numerator / denominator, 4)

    @staticmethod
    def _average(values: list[int | float]) -> float | None:
        if not values:
            return None
        return round(sum(values) / len(values), 2)

    @staticmethod
    def _percentile(values: list[int], percentile: int) -> int | None:
        if not values:
            return None
        ordered = sorted(values)
        index = min(int((percentile / 100) * (len(ordered) - 1)), len(ordered) - 1)
        return ordered[index]

    @staticmethod
    def _count_status(tickets: list[Ticket], status: TicketStatus) -> int:
        return sum(1 for ticket in tickets if ticket.status == status)

    @staticmethod
    def _group_key(value: Any, *, null_label: str | None = None) -> str:
        if value is None:
            return null_label or "none"
        if hasattr(value, "value"):
            return str(value.value)
        return str(value)

    @staticmethod
    def _rounded_float(value: Any) -> float | None:
        if value is None:
            return None
        return round(float(value), 2)

    @staticmethod
    def _rounded_int(value: Any) -> int | None:
        if value is None:
            return None
        return int(round(float(value)))

    @staticmethod
    def _average_resolution(tickets: list[Ticket]) -> float | None:
        durations = [
            (ticket.resolved_at - ticket.created_at).total_seconds()
            for ticket in tickets
            if ticket.resolved_at is not None
        ]
        if not durations:
            return None
        return round(sum(durations) / len(durations), 2)

    @staticmethod
    def _age_buckets(tickets: list[Ticket], now: datetime) -> dict[str, int]:
        buckets = {
            "under_1_hour": 0,
            "1_to_4_hours": 0,
            "4_to_24_hours": 0,
            "1_to_3_days": 0,
            "over_3_days": 0,
        }
        for ticket in tickets:
            age = (now - ticket.created_at).total_seconds()
            if age < 3600:
                buckets["under_1_hour"] += 1
            elif age < 14400:
                buckets["1_to_4_hours"] += 1
            elif age < 86400:
                buckets["4_to_24_hours"] += 1
            elif age < 259200:
                buckets["1_to_3_days"] += 1
            else:
                buckets["over_3_days"] += 1
        return buckets
