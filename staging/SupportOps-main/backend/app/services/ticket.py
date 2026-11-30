import uuid
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.ticket import Ticket, TicketStatus
from app.models.tenant import TenantMembership, TenantMembershipRole
from app.repositories.customer import CustomerRepository
from app.repositories.order import OrderRepository
from app.repositories.ticket import TicketRepository
from app.repositories.user import UserRepository
from app.schemas.ticket import TicketCreate, TicketUpdate
from app.services.ticket_summary import TicketSummaryService


logger = logging.getLogger(__name__)


class TicketService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = TicketRepository(session)
        self.customer_repository = CustomerRepository(session)
        self.order_repository = OrderRepository(session)
        self.user_repository = UserRepository(session)

    @staticmethod
    def generate_ticket_number() -> str:
        unique_suffix = uuid.uuid4().hex[:10].upper()
        return f"TKT-{unique_suffix}"

    async def create_ticket(
        self,
        payload: TicketCreate,
        commit: bool = True,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> Ticket:
        customer = (
            await self.customer_repository.get_by_id_for_tenant(
                customer_id=payload.customer_id,
                tenant_id=tenant_id,
            )
            if tenant_id is not None
            else await self.customer_repository.get_by_id(payload.customer_id)
        )

        if customer is None:
            raise ResourceNotFoundError("Customer not found.")

        effective_tenant_id = tenant_id or customer.tenant_id
        if payload.order_id is not None:
            order = await self.order_repository.get_by_id_for_tenant(
                order_id=payload.order_id,
                tenant_id=effective_tenant_id,
            )
            if order is None or order.customer_id != customer.id:
                raise ResourceNotFoundError("Order not found.")

        ticket = await self.repository.create(
            tenant_id=effective_tenant_id,
            customer_id=payload.customer_id,
            ticket_number=self.generate_ticket_number(),
            subject=payload.subject,
            description=payload.description,
            category=payload.category,
            priority=payload.priority,
            order_id=payload.order_id,
            subcategory=payload.subcategory,
            required_support_role=payload.required_support_role,
            created_by_source=payload.created_by_source,
        )

        try:
            if commit:
                await self.session.commit()
            else:
                await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Ticket conflicts with existing data.",
            ) from exc

        refreshed_ticket = (
            await self.repository.get_by_id_for_tenant(
                ticket_id=ticket.id,
                tenant_id=effective_tenant_id,
            )
            if tenant_id is not None
            else await self.repository.get_by_id(ticket.id)
        )

        if refreshed_ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        try:
            await TicketSummaryService(self.session).safe_refresh_after_mutation(
                refreshed_ticket.id,
                reason="ticket_created",
            )
        except Exception:
            logger.exception("Ticket summary refresh failed after ticket creation.")
        if commit:
            await self.session.commit()
            await self.session.refresh(refreshed_ticket)
        return refreshed_ticket

    async def get_ticket(
        self,
        ticket_id: uuid.UUID,
    ) -> Ticket:
        ticket = await self.repository.get_by_id(ticket_id)

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        return ticket

    async def get_ticket_for_tenant(
        self,
        *,
        ticket_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> Ticket:
        ticket = await self.repository.get_by_id_for_tenant(
            ticket_id=ticket_id,
            tenant_id=tenant_id,
        )

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        return ticket

    async def get_ticket_by_number(
        self,
        ticket_number: str,
    ) -> Ticket:
        ticket = await self.repository.get_by_number(ticket_number)

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        return ticket

    async def get_ticket_by_number_for_tenant(
        self,
        *,
        ticket_number: str,
        tenant_id: uuid.UUID,
    ) -> Ticket:
        ticket = await self.repository.get_by_number_for_tenant(
            ticket_number=ticket_number,
            tenant_id=tenant_id,
        )

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        return ticket

    async def list_customer_tickets(
        self,
        customer_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> list[Ticket]:
        customer = (
            await self.customer_repository.get_by_id_for_tenant(
                customer_id=customer_id,
                tenant_id=tenant_id,
            )
            if tenant_id is not None
            else await self.customer_repository.get_by_id(customer_id)
        )

        if customer is None:
            raise ResourceNotFoundError("Customer not found.")

        if tenant_id is not None:
            return await self.repository.list_by_customer_for_tenant(
                customer_id=customer_id,
                tenant_id=tenant_id,
            )

        return await self.repository.list_by_customer(customer_id)

    async def validate_assignee(
        self,
        assigned_to_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> None:
        user = await self.user_repository.get_by_id(assigned_to_id)

        if user is None:
            raise ResourceNotFoundError("Assigned user not found.")

        if not user.is_active:
            raise BusinessRuleError(
                "Tickets cannot be assigned to an inactive user.",
            )

        membership_result = await self.session.execute(
            select(TenantMembership).where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.user_id == assigned_to_id,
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
        if membership_result.scalar_one_or_none() is None:
            raise BusinessRuleError(
                "Tickets can only be assigned to active staff in this tenant.",
            )

    @staticmethod
    def apply_status_timestamps(
        ticket: Ticket,
        new_status: TicketStatus,
    ) -> None:
        now = datetime.now(timezone.utc)

        if new_status == TicketStatus.RESOLVED:
            if ticket.resolved_at is None:
                ticket.resolved_at = now

            ticket.closed_at = None
            return

        if new_status == TicketStatus.CLOSED:
            if ticket.resolved_at is None:
                ticket.resolved_at = now

            if ticket.closed_at is None:
                ticket.closed_at = now

            return

        ticket.resolved_at = None
        ticket.closed_at = None

    async def update_ticket(
        self,
        ticket_id: uuid.UUID,
        payload: TicketUpdate,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> Ticket:
        ticket = (
            await self.get_ticket_for_tenant(
                ticket_id=ticket_id,
                tenant_id=tenant_id,
            )
            if tenant_id is not None
            else await self.get_ticket(ticket_id)
        )
        provided_fields = payload.model_fields_set

        if "assigned_to_id" in provided_fields:
            if payload.assigned_to_id is not None:
                if tenant_id is None:
                    raise BusinessRuleError(
                        "Tenant context is required to assign a ticket."
                    )
                await self.validate_assignee(
                    payload.assigned_to_id,
                    tenant_id=tenant_id,
                )

            ticket.assigned_to_id = payload.assigned_to_id

        if "subject" in provided_fields:
            ticket.subject = payload.subject

        if "summary" in provided_fields:
            ticket.summary = payload.summary

        if "customer_facing_summary" in provided_fields:
            ticket.customer_facing_summary = payload.customer_facing_summary

        if "internal_ai_summary" in provided_fields:
            ticket.internal_ai_summary = payload.internal_ai_summary

        if "subcategory" in provided_fields:
            ticket.subcategory = payload.subcategory

        if "required_support_role" in provided_fields:
            ticket.required_support_role = payload.required_support_role

        if "priority" in provided_fields:
            ticket.priority = payload.priority

        if "category" in provided_fields:
            ticket.category = payload.category

        try:
            try:
                await TicketSummaryService(self.session).safe_refresh_after_mutation(
                    ticket.id,
                    reason="ticket_updated",
                )
            except Exception:
                logger.exception("Ticket summary refresh failed after ticket update.")
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Ticket update conflicts with existing data.",
            ) from exc

        await self.session.refresh(ticket)

        return ticket
