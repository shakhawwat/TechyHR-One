from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.models.tenant import TenantMembershipRole
from app.schemas.common import EntitySchema


class StaffInvitationQueueProvisioning(BaseModel):
    queue_id: UUID
    skill_level: str = Field(default="standard", max_length=50)
    responsibility_type: str = Field(default="secondary", max_length=50)
    is_active: bool = True


class StaffInvitationSupportAgentProvisioning(BaseModel):
    availability_status: str = Field(default="offline", max_length=50)
    is_assignable: bool = True
    max_active_assignments: int | None = Field(default=10, gt=0)
    queue_memberships: list[StaffInvitationQueueProvisioning] = Field(default_factory=list)


class StaffInvitationCreate(BaseModel):
    email: EmailStr
    role: TenantMembershipRole
    expires_in_hours: int = Field(default=72, ge=1, le=168)
    support_agent: StaffInvitationSupportAgentProvisioning | None = None

    @model_validator(mode="after")
    def validate_support_agent_provisioning(self) -> "StaffInvitationCreate":
        if self.support_agent is not None and self.role != TenantMembershipRole.SUPPORT_AGENT:
            raise ValueError(
                "Support-agent provisioning is only valid for support_agent invitations."
            )
        return self


class StaffInvitationResend(BaseModel):
    expires_in_hours: int = Field(default=72, ge=1, le=168)


class StaffInvitationRead(EntitySchema):
    tenant_id: UUID
    invited_email: EmailStr
    intended_role: str
    invited_by_user_id: UUID
    status: str
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    accepted_by_user_id: UUID | None
    delivery_status: str
    delivery_error: str | None
    delivery_attempted_at: datetime | None
    reissued_at: datetime | None


class StaffInvitationCreateResponse(BaseModel):
    invitation: StaffInvitationRead
    invitation_token: str
    invitation_url: str
    delivery_status: str
    delivery_error: str | None


class StaffInvitationResendResponse(BaseModel):
    invitation: StaffInvitationRead
    invitation_token: str
    invitation_url: str
    delivery_status: str
    delivery_error: str | None


class StaffInvitationExchange(BaseModel):
    invitation_token: str = Field(min_length=32, max_length=512)
    full_name: str | None = Field(default=None, min_length=2, max_length=255)


class StaffInvitationPreview(BaseModel):
    invitation_token: str = Field(min_length=32, max_length=512)


class StaffInvitationPreviewResponse(BaseModel):
    invited_email: EmailStr
    workspace_name: str
    role: TenantMembershipRole
    expires_at: datetime


class StaffInvitationExchangeResponse(BaseModel):
    user_id: UUID
    tenant_id: UUID
    membership_id: UUID
    role: TenantMembershipRole
    invitation_id: UUID
