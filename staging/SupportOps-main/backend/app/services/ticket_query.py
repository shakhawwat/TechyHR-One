import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Select,
    String,
    and_,
    case,
    cast,
    func,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.agent_run import AgentRun
from app.models.agent_run import AgentRunStatus
from app.models.approval_request import ApprovalRequest
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.models.support_queue import SupportQueue
from app.models.ticket import Ticket, TicketCategory, TicketPriority, TicketStatus
from app.models.ticket_assignment import TicketAssignment
from app.models.tenant import TenantMembershipRole
from app.models.user import User
from app.schemas.ticket import TicketListItem, TicketListResponse
from app.services.approval_action_types import (
    approval_action_type_expression,
)
from app.services.pagination import normalize_pagination, total_pages
from app.services.ticket_sla import TicketSLAService


AssignedUser = aliased(User)


class TicketQueryService:
    SORT_COLUMNS = {
        "created_at": Ticket.created_at,
        "updated_at": Ticket.updated_at,
        "ticket_number": Ticket.ticket_number,
        "priority": Ticket.priority,
        "status": Ticket.status,
    }

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_tickets(
        self,
        *,
        current_user: User,
        current_role: TenantMembershipRole,
        tenant_id: uuid.UUID,
        page: int = 1,
        page_size: int = 25,
        search: str | None = None,
        status: TicketStatus | None = None,
        priority: TicketPriority | None = None,
        category: TicketCategory | None = None,
        customer_id: uuid.UUID | None = None,
        assigned_agent_id: uuid.UUID | None = None,
        queue_id: uuid.UUID | None = None,
        is_assigned: bool | None = None,
        requires_approval: bool | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> TicketListResponse:
        page, page_size = normalize_pagination(page, page_size)

        active_assignment = self._active_assignment_subquery()
        approval_summary = self._approval_summary_subquery()

        base = (
            select(Ticket.id)
            .join(Customer, Customer.id == Ticket.customer_id)
            .join(User, User.id == Customer.user_id)
            .outerjoin(
                active_assignment,
                active_assignment.c.ticket_id == Ticket.id,
            )
            .outerjoin(
                approval_summary,
                approval_summary.c.ticket_id == Ticket.id,
            )
        )

        base = self._apply_authorization(base, current_user, current_role)
        base = base.where(Ticket.tenant_id == tenant_id)
        base = self._apply_filters(
            base,
            active_assignment=active_assignment,
            approval_summary=approval_summary,
            search=search,
            status=status,
            priority=priority,
            category=category,
            customer_id=customer_id,
            assigned_agent_id=assigned_agent_id,
            queue_id=queue_id,
            is_assigned=is_assigned,
            requires_approval=requires_approval,
            created_from=created_from,
            created_to=created_to,
        )

        total = await self._count(base)

        sort_column = self.SORT_COLUMNS.get(sort_by, Ticket.created_at)
        ordering = (
            sort_column.asc()
            if sort_order == "asc"
            else sort_column.desc()
        )

        page_ids_statement = (
            base.order_by(ordering, Ticket.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        page_ids = [
            row[0]
            for row in (await self.session.execute(page_ids_statement)).all()
        ]

        if not page_ids:
            return TicketListResponse(
                items=[],
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages(total, page_size),
            )

        rows_statement = (
            select(
                Ticket.id,
                Ticket.created_at,
                Ticket.updated_at,
                Ticket.customer_id,
                User.full_name.label("customer_name"),
                User.email.label("customer_email"),
                Ticket.ticket_number,
                Ticket.subject,
                Ticket.status,
                Ticket.priority,
                Ticket.category,
                Ticket.assigned_to_id.label("assigned_agent_id"),
                AssignedUser.full_name.label("assigned_agent_name"),
                active_assignment.c.queue_id,
                active_assignment.c.queue_name,
                func.coalesce(
                    approval_summary.c.requires_approval,
                    False,
                ).label("requires_approval"),
                approval_summary.c.approval_status,
            )
            .join(Customer, Customer.id == Ticket.customer_id)
            .join(User, User.id == Customer.user_id)
            .outerjoin(
                AssignedUser,
                AssignedUser.id == Ticket.assigned_to_id,
            )
            .outerjoin(
                active_assignment,
                active_assignment.c.ticket_id == Ticket.id,
            )
            .outerjoin(
                approval_summary,
                approval_summary.c.ticket_id == Ticket.id,
            )
            .where(Ticket.id.in_(page_ids))
            .order_by(ordering, Ticket.id.desc())
        )

        rows = (await self.session.execute(rows_statement)).all()
        now = datetime.now(timezone.utc)
        sla_metadata_by_ticket = await self._sla_metadata_by_ticket(page_ids)
        message_metadata_by_ticket = await self._message_metadata_by_ticket(page_ids)
        items = [
            TicketListItem(
                id=row.id,
                created_at=row.created_at,
                updated_at=row.updated_at,
                customer_id=row.customer_id,
                customer_name=row.customer_name,
                customer_email=row.customer_email,
                ticket_number=row.ticket_number,
                subject=row.subject,
                status=row.status,
                priority=row.priority,
                category=row.category,
                assigned_agent_id=row.assigned_agent_id,
                assigned_agent_name=row.assigned_agent_name,
                queue_id=row.queue_id,
                queue_name=row.queue_name,
                requires_approval=bool(row.requires_approval),
                approval_status=row.approval_status,
                sla_state=TicketSLAService.get_ticket_sla_state(
                    ticket_status=row.status,
                    metadata=sla_metadata_by_ticket.get(row.id),
                    evaluated_at=now,
                ),
                age_seconds=max(
                    int((now - row.created_at).total_seconds()),
                    0,
                ),
                last_activity_at=row.updated_at,
                last_message_at=message_metadata_by_ticket.get(row.id, {}).get(
                    "last_message_at"
                ),
                last_customer_message_at=message_metadata_by_ticket.get(
                    row.id, {}
                ).get("last_customer_message_at"),
                last_message_preview=message_metadata_by_ticket.get(row.id, {}).get(
                    "last_message_preview"
                ),
                needs_agent_response=bool(
                    message_metadata_by_ticket.get(row.id, {}).get(
                        "needs_agent_response",
                        False,
                    )
                ),
            )
            for row in rows
        ]

        return TicketListResponse(
            items=items,
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages(total, page_size),
        )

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
    def _approval_summary_subquery():
        return (
            select(
                AgentRun.ticket_id.label("ticket_id"),
                (
                    func.sum(
                        case(
                            (AgentRun.requires_approval.is_(True), 1),
                            else_=0,
                        )
                    )
                    > 0
                ).label("requires_approval"),
                func.max(cast(ApprovalRequest.status, String)).label(
                    "approval_status"
                ),
            )
            .outerjoin(
                ApprovalRequest,
                ApprovalRequest.agent_run_id == AgentRun.id,
            )
            .group_by(AgentRun.ticket_id)
            .subquery()
        )

    async def _sla_metadata_by_ticket(
        self,
        ticket_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, dict[str, object]]:
        action_type = approval_action_type_expression()
        statement = (
            select(
                AgentRun.ticket_id,
                AgentRun.state_json,
            )
            .outerjoin(
                ApprovalRequest,
                ApprovalRequest.agent_run_id == AgentRun.id,
            )
            .where(
                AgentRun.ticket_id.in_(ticket_ids),
                AgentRun.status == AgentRunStatus.WAITING_FOR_APPROVAL,
                AgentRun.requires_approval.is_(True),
                action_type == "escalation_handoff",
            )
            .order_by(
                AgentRun.ticket_id,
                AgentRun.created_at.desc(),
                AgentRun.id.desc(),
            )
            .distinct(AgentRun.ticket_id)
        )
        rows = (await self.session.execute(statement)).all()
        return {
            row.ticket_id: dict(row.state_json or {})
            for row in rows
        }

    async def _message_metadata_by_ticket(
        self,
        ticket_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, dict[str, object]]:
        ranked_messages = (
            select(
                Conversation.ticket_id.label("ticket_id"),
                Message.created_at.label("created_at"),
                Message.content.label("content"),
                Message.sender_type.label("sender_type"),
                func.row_number()
                .over(
                    partition_by=Conversation.ticket_id,
                    order_by=(Message.created_at.desc(), Message.id.desc()),
                )
                .label("latest_rank"),
            )
            .join(
                Conversation,
                Conversation.id == Message.conversation_id,
            )
            .where(
                Conversation.ticket_id.in_(ticket_ids),
                Message.visibility == MessageVisibility.CUSTOMER_VISIBLE,
            )
            .subquery()
        )
        statement = (
            select(
                ranked_messages.c.ticket_id,
                func.max(
                    case(
                        (
                            ranked_messages.c.latest_rank == 1,
                            ranked_messages.c.created_at,
                        ),
                    )
                ).label("last_message_at"),
                func.max(
                    case(
                        (
                            ranked_messages.c.latest_rank == 1,
                            ranked_messages.c.content,
                        ),
                    )
                ).label("last_message_preview"),
                func.max(
                    case(
                        (
                            ranked_messages.c.sender_type
                            == MessageSenderType.CUSTOMER,
                            ranked_messages.c.created_at,
                        ),
                    )
                ).label("last_customer_message_at"),
                func.max(
                    case(
                        (
                            ranked_messages.c.sender_type
                            == MessageSenderType.SUPPORT_AGENT,
                            ranked_messages.c.created_at,
                        ),
                    )
                ).label("last_support_message_at"),
            )
            .select_from(ranked_messages)
            .group_by(ranked_messages.c.ticket_id)
        )
        rows = (await self.session.execute(statement)).all()
        metadata: dict[uuid.UUID, dict[str, object]] = {}
        for row in rows:
            last_customer_message_at = row.last_customer_message_at
            last_support_message_at = row.last_support_message_at
            metadata[row.ticket_id] = {
                "last_message_at": row.last_message_at,
                "last_customer_message_at": last_customer_message_at,
                "last_message_preview": (
                    row.last_message_preview[:140]
                    if row.last_message_preview is not None
                    else None
                ),
                "needs_agent_response": bool(
                    last_customer_message_at is not None
                    and (
                        last_support_message_at is None
                        or last_customer_message_at > last_support_message_at
                    )
                ),
            }

        return metadata

    @staticmethod
    def _apply_authorization(
        statement: Select[tuple[uuid.UUID]],
        current_user: User,
        current_role: TenantMembershipRole,
    ) -> Select[tuple[uuid.UUID]]:
        if current_role in {
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        }:
            return statement

        return statement.where(Ticket.assigned_to_id == current_user.id)

    @staticmethod
    def _apply_filters(
        statement: Select[tuple[uuid.UUID]],
        *,
        active_assignment,
        approval_summary,
        search: str | None,
        status: TicketStatus | None,
        priority: TicketPriority | None,
        category: TicketCategory | None,
        customer_id: uuid.UUID | None,
        assigned_agent_id: uuid.UUID | None,
        queue_id: uuid.UUID | None,
        is_assigned: bool | None,
        requires_approval: bool | None,
        created_from: datetime | None,
        created_to: datetime | None,
    ) -> Select[tuple[uuid.UUID]]:
        filters = []

        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    Ticket.ticket_number.ilike(pattern),
                    Ticket.subject.ilike(pattern),
                    User.full_name.ilike(pattern),
                    User.email.ilike(pattern),
                )
            )

        if status is not None:
            filters.append(Ticket.status == status)
        if priority is not None:
            filters.append(Ticket.priority == priority)
        if category is not None:
            filters.append(Ticket.category == category)
        if customer_id is not None:
            filters.append(Ticket.customer_id == customer_id)
        if assigned_agent_id is not None:
            filters.append(Ticket.assigned_to_id == assigned_agent_id)
        if queue_id is not None:
            filters.append(active_assignment.c.queue_id == queue_id)
        if is_assigned is True:
            filters.append(Ticket.assigned_to_id.is_not(None))
        if is_assigned is False:
            filters.append(Ticket.assigned_to_id.is_(None))
        if requires_approval is not None:
            filters.append(
                func.coalesce(
                    approval_summary.c.requires_approval,
                    False,
                )
                == requires_approval
            )
        if created_from is not None:
            filters.append(Ticket.created_at >= created_from)
        if created_to is not None:
            filters.append(Ticket.created_at <= created_to)

        if filters:
            statement = statement.where(and_(*filters))

        return statement

    async def _count(
        self,
        statement: Select[tuple[uuid.UUID]],
    ) -> int:
        count_statement = select(func.count()).select_from(
            statement.order_by(None).subquery()
        )
        return int((await self.session.execute(count_statement)).scalar_one())
