import math
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.platform_auth import PlatformAdminContext
from app.core.exceptions import ResourceNotFoundError
from app.models.agent_run import AgentRun
from app.models.approval_request import ApprovalRequest
from app.models.customer import Customer
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import Tenant, TenantMembership, TenantMembershipRole, TenantStatus
from app.models.ticket import Ticket, TicketStatus
from app.models.user import User
from app.schemas.platform import (
    PlatformAccessRead,
    PlatformOverviewRead,
    PlatformTenantDetailRead,
    PlatformTenantListRead,
    PlatformTenantSummaryRead,
)


router = APIRouter(
    prefix="/platform",
    tags=["Platform"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


async def _count(
    session: AsyncSession,
    statement,
) -> int:
    result = await session.execute(statement)
    return int(result.scalar_one() or 0)


async def _tenant_summary(
    session: AsyncSession,
    tenant: Tenant,
) -> PlatformTenantSummaryRead:
    membership_count = await _count(
        session,
        select(func.count(TenantMembership.id)).where(
            TenantMembership.tenant_id == tenant.id,
        ),
    )
    administrator_count = await _count(
        session,
        select(func.count(TenantMembership.id)).where(
            TenantMembership.tenant_id == tenant.id,
            TenantMembership.role == TenantMembershipRole.ADMINISTRATOR,
        ),
    )
    supervisor_count = await _count(
        session,
        select(func.count(TenantMembership.id)).where(
            TenantMembership.tenant_id == tenant.id,
            TenantMembership.role == TenantMembershipRole.SUPERVISOR,
        ),
    )
    support_agent_count = await _count(
        session,
        select(func.count(TenantMembership.id)).where(
            TenantMembership.tenant_id == tenant.id,
            TenantMembership.role == TenantMembershipRole.SUPPORT_AGENT,
        ),
    )
    customer_membership_count = await _count(
        session,
        select(func.count(TenantMembership.id)).where(
            TenantMembership.tenant_id == tenant.id,
            TenantMembership.role == TenantMembershipRole.CUSTOMER,
        ),
    )
    customer_count = await _count(
        session,
        select(func.count(Customer.id)).where(Customer.tenant_id == tenant.id),
    )
    support_queue_count = await _count(
        session,
        select(func.count(SupportQueue.id)).where(
            SupportQueue.tenant_id == tenant.id,
        ),
    )
    support_agent_profile_count = await _count(
        session,
        select(func.count(SupportAgentProfile.id)).where(
            SupportAgentProfile.tenant_id == tenant.id,
        ),
    )
    ticket_count = await _count(
        session,
        select(func.count(Ticket.id)).where(Ticket.tenant_id == tenant.id),
    )
    open_ticket_count = await _count(
        session,
        select(func.count(Ticket.id)).where(
            Ticket.tenant_id == tenant.id,
            Ticket.status != TicketStatus.CLOSED,
        ),
    )
    return PlatformTenantSummaryRead(
        id=tenant.id,
        name=tenant.name,
        slug=tenant.slug,
        status=tenant.status,
        created_at=tenant.created_at,
        membership_count=membership_count,
        administrator_count=administrator_count,
        supervisor_count=supervisor_count,
        support_agent_count=support_agent_count,
        customer_membership_count=customer_membership_count,
        customer_count=customer_count,
        support_queue_count=support_queue_count,
        support_agent_profile_count=support_agent_profile_count,
        ticket_count=ticket_count,
        open_ticket_count=open_ticket_count,
    )


@router.get("/access", response_model=PlatformAccessRead)
async def get_platform_access(
    context: PlatformAdminContext,
) -> PlatformAccessRead:
    return PlatformAccessRead(
        user_id=context.user.id,
        role=context.role.value,
        active=context.access.is_active,
    )


@router.get("/overview", response_model=PlatformOverviewRead)
async def get_platform_overview(
    _: PlatformAdminContext,
    session: DatabaseSession,
) -> PlatformOverviewRead:
    tenant_count = await _count(session, select(func.count(Tenant.id)))
    active_tenant_count = await _count(
        session,
        select(func.count(Tenant.id)).where(Tenant.status == TenantStatus.ACTIVE),
    )
    inactive_tenant_count = await _count(
        session,
        select(func.count(Tenant.id)).where(Tenant.status == TenantStatus.INACTIVE),
    )
    membership_count = await _count(
        session,
        select(func.count(TenantMembership.id)),
    )
    user_count = await _count(session, select(func.count(User.id)))
    customer_count = await _count(session, select(func.count(Customer.id)))
    support_agent_count = await _count(
        session,
        select(func.count(SupportAgentProfile.id)),
    )
    ticket_count = await _count(session, select(func.count(Ticket.id)))
    open_ticket_count = await _count(
        session,
        select(func.count(Ticket.id)).where(Ticket.status != TicketStatus.CLOSED),
    )
    return PlatformOverviewRead(
        tenant_count=tenant_count,
        active_tenant_count=active_tenant_count,
        inactive_tenant_count=inactive_tenant_count,
        membership_count=membership_count,
        user_count=user_count,
        customer_count=customer_count,
        support_agent_count=support_agent_count,
        ticket_count=ticket_count,
        open_ticket_count=open_ticket_count,
    )


@router.get("/tenants", response_model=PlatformTenantListRead)
async def list_platform_tenants(
    _: PlatformAdminContext,
    session: DatabaseSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None),
) -> PlatformTenantListRead:
    filters = []
    if search:
        pattern = f"%{search.strip().lower()}%"
        filters.append(
            func.lower(Tenant.name).like(pattern)
            | func.lower(Tenant.slug).like(pattern)
        )

    total = await _count(
        session,
        select(func.count(Tenant.id)).where(*filters),
    )
    result = await session.execute(
        select(Tenant)
        .where(*filters)
        .order_by(Tenant.created_at.desc(), Tenant.name)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    tenants = list(result.scalars().all())
    items = [
        await _tenant_summary(session, tenant)
        for tenant in tenants
    ]
    return PlatformTenantListRead(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        total_pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/tenants/{tenant_id}", response_model=PlatformTenantDetailRead)
async def get_platform_tenant_detail(
    tenant_id: uuid.UUID,
    _: PlatformAdminContext,
    session: DatabaseSession,
) -> PlatformTenantDetailRead:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise ResourceNotFoundError("Tenant not found.")

    summary = await _tenant_summary(session, tenant)
    agent_run_count = await _count(
        session,
        select(func.count(AgentRun.id))
        .join(Ticket, AgentRun.ticket_id == Ticket.id)
        .where(Ticket.tenant_id == tenant.id),
    )
    approval_request_count = await _count(
        session,
        select(func.count(ApprovalRequest.id))
        .join(AgentRun, ApprovalRequest.agent_run_id == AgentRun.id)
        .join(Ticket, AgentRun.ticket_id == Ticket.id)
        .where(Ticket.tenant_id == tenant.id),
    )
    return PlatformTenantDetailRead(
        **summary.model_dump(),
        agent_run_count=agent_run_count,
        approval_request_count=approval_request_count,
    )
