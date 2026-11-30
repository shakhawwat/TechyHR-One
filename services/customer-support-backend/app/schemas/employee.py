from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.models.tenant import TenantMembershipRole
from app.schemas.assignment import SupportAgentProfileRead
from app.schemas.common import EntitySchema


class EmployeeRead(EntitySchema):
    membership_id: UUID
    tenant_id: UUID
    user_id: UUID
    email: str
    full_name: str
    role: TenantMembershipRole
    is_active: bool
    support_agent_profile: SupportAgentProfileRead | None = None


class EmployeeUpdate(BaseModel):
    role: TenantMembershipRole | None = None
    is_active: bool | None = None


class EmployeeListResponse(BaseModel):
    employees: list[EmployeeRead]
    page: int
    page_size: int
    total: int
    total_pages: int
    generated_at: datetime
