import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Select, String, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.agent_run import AgentRiskLevel, AgentRun
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.customer import Customer
from app.models.support_queue import SupportQueue
from app.models.ticket import Ticket
from app.models.ticket_assignment import TicketAssignment
from app.models.tenant import TenantMembershipRole
from app.models.user import User
from app.schemas.agent import ApprovalListItem, ApprovalListResponse
from app.services.approval_action_types import (
    approval_action_type_expression,
    normalize_approval_action_type,
)
from app.services.pagination import normalize_pagination, total_pages


CustomerUser = aliased(User)
RequestedByUser = aliased(User)
ReviewedByUser = aliased(User)


class ApprovalQueryService:
    SORT_COLUMNS = {
        "created_at": ApprovalRequest.created_at,
        "reviewed_at": ApprovalRequest.reviewed_at,
        "status": ApprovalRequest.status,
        "risk_level": AgentRun.risk_level,
    }

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_approvals(
        self,
        *,
        current_user: User,
        current_role: TenantMembershipRole,
        tenant_id: uuid.UUID,
        page: int = 1,
        page_size: int = 25,
        search: str | None = None,
        status: ApprovalStatus | None = None,
        action_type: str | None = None,
        queue_id: uuid.UUID | None = None,
        ticket_id: uuid.UUID | None = None,
        customer_id: uuid.UUID | None = None,
        agent_run_id: uuid.UUID | None = None,
        requested_by_user_id: uuid.UUID | None = None,
        reviewed_by_user_id: uuid.UUID | None = None,
        risk_level: AgentRiskLevel | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        reviewed_from: datetime | None = None,
        reviewed_to: datetime | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> ApprovalListResponse:
        page, page_size = normalize_pagination(page, page_size)
        active_assignment = self._active_assignment_subquery()
        action_expr = self._action_type_expression()

        base = (
            select(ApprovalRequest.id)
            .join(AgentRun, AgentRun.id == ApprovalRequest.agent_run_id)
            .join(Ticket, Ticket.id == AgentRun.ticket_id)
            .join(Customer, Customer.id == Ticket.customer_id)
            .join(CustomerUser, CustomerUser.id == Customer.user_id)
            .where(Ticket.tenant_id == tenant_id)
            .outerjoin(
                active_assignment,
                active_assignment.c.ticket_id == Ticket.id,
            )
        )
        base = self._apply_authorization(base, current_user, current_role)
        base = self._apply_filters(
            base,
            active_assignment=active_assignment,
            action_expr=action_expr,
            search=search,
            status=status,
            action_type=action_type,
            queue_id=queue_id,
            ticket_id=ticket_id,
            customer_id=customer_id,
            agent_run_id=agent_run_id,
            requested_by_user_id=requested_by_user_id,
            reviewed_by_user_id=reviewed_by_user_id,
            risk_level=risk_level,
            created_from=created_from,
            created_to=created_to,
            reviewed_from=reviewed_from,
            reviewed_to=reviewed_to,
        )

        total = await self._count(base)
        sort_column = (
            action_expr
            if sort_by == "action_type"
            else self.SORT_COLUMNS.get(sort_by, ApprovalRequest.created_at)
        )
        ordering = sort_column.asc() if sort_order == "asc" else sort_column.desc()
        page_ids = [
            row[0]
            for row in (
                await self.session.execute(
                    base.order_by(ordering, ApprovalRequest.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        ]

        if not page_ids:
            return ApprovalListResponse(
                items=[],
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages(total, page_size),
            )

        rows = (
            await self.session.execute(
                select(
                    ApprovalRequest.id,
                    ApprovalRequest.created_at,
                    ApprovalRequest.updated_at,
                    ApprovalRequest.agent_run_id,
                    ApprovalRequest.requested_by_id,
                    RequestedByUser.full_name.label("requested_by_name"),
                    ApprovalRequest.reviewed_by_id,
                    ReviewedByUser.full_name.label("reviewed_by_name"),
                    ApprovalRequest.status,
                    ApprovalRequest.reason,
                    ApprovalRequest.approval_metadata,
                    ApprovalRequest.reviewed_at,
                    AgentRun.ticket_id,
                    AgentRun.risk_level,
                    Ticket.ticket_number,
                    Ticket.subject.label("ticket_subject"),
                    Ticket.customer_id,
                    CustomerUser.full_name.label("customer_name"),
                    active_assignment.c.queue_id,
                    active_assignment.c.queue_name,
                    action_expr.label("action_type"),
                )
                .join(AgentRun, AgentRun.id == ApprovalRequest.agent_run_id)
                .join(Ticket, Ticket.id == AgentRun.ticket_id)
                .join(Customer, Customer.id == Ticket.customer_id)
                .join(CustomerUser, CustomerUser.id == Customer.user_id)
                .outerjoin(
                    RequestedByUser,
                    RequestedByUser.id == ApprovalRequest.requested_by_id,
                )
                .outerjoin(
                    ReviewedByUser,
                    ReviewedByUser.id == ApprovalRequest.reviewed_by_id,
                )
                .outerjoin(
                    active_assignment,
                    active_assignment.c.ticket_id == Ticket.id,
                )
                .where(ApprovalRequest.id.in_(page_ids))
                .where(Ticket.tenant_id == tenant_id)
                .order_by(ordering, ApprovalRequest.id.desc())
            )
        ).all()

        now = datetime.now(timezone.utc)
        return ApprovalListResponse(
            items=[
                ApprovalListItem(
                    id=row.id,
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                    ticket_id=row.ticket_id,
                    ticket_number=row.ticket_number,
                    ticket_subject=row.ticket_subject,
                    customer_id=row.customer_id,
                    customer_name=row.customer_name,
                    agent_run_id=row.agent_run_id,
                    action_type=row.action_type,
                    status=row.status,
                    risk_level=row.risk_level,
                    queue_id=row.queue_id,
                    queue_name=row.queue_name,
                    requested_by_user_id=row.requested_by_id,
                    requested_by_name=row.requested_by_name,
                    reviewed_by_user_id=row.reviewed_by_id,
                    reviewed_by_name=row.reviewed_by_name,
                    reviewed_at=row.reviewed_at,
                    age_seconds=max(
                        int((now - row.created_at).total_seconds()),
                        0,
                    ),
                    review_duration_seconds=self._review_duration_seconds(row),
                    recommendation_summary=self._summary(row.reason),
                    reason_codes=self._reason_codes(row.approval_metadata),
                    has_evidence=bool(row.approval_metadata),
                )
                for row in rows
            ],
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
    def _action_type_expression():
        return approval_action_type_expression()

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
        action_expr,
        search: str | None,
        status: ApprovalStatus | None,
        action_type: str | None,
        queue_id: uuid.UUID | None,
        ticket_id: uuid.UUID | None,
        customer_id: uuid.UUID | None,
        agent_run_id: uuid.UUID | None,
        requested_by_user_id: uuid.UUID | None,
        reviewed_by_user_id: uuid.UUID | None,
        risk_level: AgentRiskLevel | None,
        created_from: datetime | None,
        created_to: datetime | None,
        reviewed_from: datetime | None,
        reviewed_to: datetime | None,
    ) -> Select[tuple[uuid.UUID]]:
        filters = []
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    cast(ApprovalRequest.id, String).ilike(pattern),
                    Ticket.ticket_number.ilike(pattern),
                    Ticket.subject.ilike(pattern),
                    CustomerUser.full_name.ilike(pattern),
                    CustomerUser.email.ilike(pattern),
                    action_expr.ilike(pattern),
                    ApprovalRequest.reason.ilike(pattern),
                    active_assignment.c.queue_name.ilike(pattern),
                )
            )
        if status is not None:
            filters.append(ApprovalRequest.status == status)
        if action_type:
            normalized_action_type = normalize_approval_action_type(
                action_type
            )
            filters.append(action_expr == normalized_action_type)
        if queue_id is not None:
            filters.append(active_assignment.c.queue_id == queue_id)
        if ticket_id is not None:
            filters.append(AgentRun.ticket_id == ticket_id)
        if customer_id is not None:
            filters.append(Ticket.customer_id == customer_id)
        if agent_run_id is not None:
            filters.append(ApprovalRequest.agent_run_id == agent_run_id)
        if requested_by_user_id is not None:
            filters.append(ApprovalRequest.requested_by_id == requested_by_user_id)
        if reviewed_by_user_id is not None:
            filters.append(ApprovalRequest.reviewed_by_id == reviewed_by_user_id)
        if risk_level is not None:
            filters.append(AgentRun.risk_level == risk_level)
        if created_from is not None:
            filters.append(ApprovalRequest.created_at >= created_from)
        if created_to is not None:
            filters.append(ApprovalRequest.created_at <= created_to)
        if reviewed_from is not None:
            filters.append(ApprovalRequest.reviewed_at >= reviewed_from)
        if reviewed_to is not None:
            filters.append(ApprovalRequest.reviewed_at <= reviewed_to)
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

    @staticmethod
    def _summary(reason: str | None) -> str | None:
        if not reason:
            return None
        value = " ".join(reason.split())
        return value if len(value) <= 180 else f"{value[:177]}..."

    @staticmethod
    def _reason_codes(metadata: dict[str, Any] | None) -> list[str]:
        if not metadata:
            return []
        candidates = [
            metadata.get("reason_codes"),
            (metadata.get("refund_eligibility") or {}).get("reason_codes")
            if isinstance(metadata.get("refund_eligibility"), dict)
            else None,
            (metadata.get("return_replacement_eligibility") or {}).get(
                "reason_codes"
            )
            if isinstance(
                metadata.get("return_replacement_eligibility"),
                dict,
            )
            else None,
            (metadata.get("cancellation_eligibility") or {}).get("reason_codes")
            if isinstance(metadata.get("cancellation_eligibility"), dict)
            else None,
            (metadata.get("payment_issue_analysis") or {}).get("reason_codes")
            if isinstance(metadata.get("payment_issue_analysis"), dict)
            else None,
        ]
        for value in candidates:
            if isinstance(value, list):
                return [str(item) for item in value[:8]]
        return []

    @staticmethod
    def _review_duration_seconds(row: object) -> int | None:
        reviewed_at = getattr(row, "reviewed_at", None)
        created_at = getattr(row, "created_at", None)
        if reviewed_at is None or created_at is None:
            return None
        return max(int((reviewed_at - created_at).total_seconds()), 0)
