from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.models.tenant import TenantStatus


class PlatformAccessRead(BaseModel):
    user_id: UUID
    role: str
    active: bool


class PlatformOverviewRead(BaseModel):
    tenant_count: int
    active_tenant_count: int
    inactive_tenant_count: int
    membership_count: int
    user_count: int
    customer_count: int
    support_agent_count: int
    ticket_count: int
    open_ticket_count: int


class PlatformTenantSummaryRead(BaseModel):
    id: UUID
    name: str
    slug: str
    status: TenantStatus
    created_at: datetime
    membership_count: int
    administrator_count: int
    supervisor_count: int
    support_agent_count: int
    customer_membership_count: int
    customer_count: int
    support_queue_count: int
    support_agent_profile_count: int
    ticket_count: int
    open_ticket_count: int


class PlatformTenantListRead(BaseModel):
    items: list[PlatformTenantSummaryRead]
    page: int
    page_size: int
    total: int
    total_pages: int


class PlatformTenantDetailRead(PlatformTenantSummaryRead):
    agent_run_count: int
    approval_request_count: int
