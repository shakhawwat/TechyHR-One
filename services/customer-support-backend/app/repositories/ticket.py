import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ticket import Ticket


class TicketRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        ticket_id: uuid.UUID,
    ) -> Ticket | None:
        return await self.session.get(Ticket, ticket_id)

    async def get_by_id_for_tenant(
        self,
        *,
        ticket_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> Ticket | None:
        statement = select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.tenant_id == tenant_id,
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_number(
        self,
        ticket_number: str,
    ) -> Ticket | None:
        statement = select(Ticket).where(
            Ticket.ticket_number == ticket_number,
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_number_for_tenant(
        self,
        *,
        ticket_number: str,
        tenant_id: uuid.UUID,
    ) -> Ticket | None:
        statement = select(Ticket).where(
            Ticket.ticket_number == ticket_number,
            Ticket.tenant_id == tenant_id,
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_customer(
        self,
        customer_id: uuid.UUID,
    ) -> list[Ticket]:
        statement = (
            select(Ticket)
            .where(Ticket.customer_id == customer_id)
            .order_by(Ticket.created_at.desc())
        )

        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def list_by_customer_for_tenant(
        self,
        *,
        customer_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> list[Ticket]:
        statement = (
            select(Ticket)
            .where(
                Ticket.customer_id == customer_id,
                Ticket.tenant_id == tenant_id,
            )
            .order_by(Ticket.created_at.desc())
        )

        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        tenant_id: uuid.UUID,
        customer_id: uuid.UUID,
        ticket_number: str,
        subject: str,
        category: object,
        priority: object,
        description: str | None = None,
        order_id: uuid.UUID | None = None,
        subcategory: str | None = None,
        required_support_role: str | None = None,
        created_by_source: str = "manual",
    ) -> Ticket:
        ticket = Ticket(
            tenant_id=tenant_id,
            customer_id=customer_id,
            ticket_number=ticket_number,
            subject=subject,
            description=description,
            category=category,
            priority=priority,
            order_id=order_id,
            subcategory=subcategory,
            required_support_role=required_support_role,
            created_by_source=created_by_source,
        )

        self.session.add(ticket)
        await self.session.flush()
        await self.session.refresh(ticket)

        return ticket
