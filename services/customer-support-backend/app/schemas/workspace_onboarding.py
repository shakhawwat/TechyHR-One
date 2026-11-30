from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from app.models.tenant import (
    TenantMembershipRole,
    TenantStatus,
)
from app.models.company_profile import CompanyDomainVerificationStatus
from app.schemas.commercial import SubscriptionRead
from app.models.workspace_onboarding import (
    WorkspaceOnboardingStatus,
)
from app.schemas.auth import (
    TenantContextResponse,
    TenantMembershipOptionResponse,
)


class WorkspaceCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    name: str = Field(
        min_length=2,
        max_length=255,
    )

    slug: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
        pattern=r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$",
    )

    @field_validator("name")
    @classmethod
    def normalize_name(
        cls,
        value: str,
    ) -> str:
        normalized = " ".join(
            value.strip().split()
        )

        if len(normalized) < 2:
            raise ValueError(
                "Workspace name must contain at least 2 characters."
            )

        return normalized

    @field_validator("slug")
    @classmethod
    def normalize_slug(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        return value.strip().lower()


class WorkspaceTenantRead(BaseModel):
    id: UUID
    name: str
    slug: str
    status: TenantStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
    )


class WorkspaceMembershipRead(BaseModel):
    id: UUID
    tenant_id: UUID
    user_id: UUID
    role: TenantMembershipRole
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
    )


class CompanyProfileUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    website: str = Field(
        min_length=4,
        max_length=500,
    )

    industry: str = Field(
        min_length=2,
        max_length=100,
    )

    company_size: str | None = Field(
        default=None,
        max_length=50,
    )

    country: str | None = Field(
        default=None,
        max_length=100,
    )

    timezone: str = Field(
        min_length=2,
        max_length=100,
    )

    primary_language: str = Field(
        min_length=2,
        max_length=50,
    )

    monthly_support_volume: int | None = Field(
        default=None,
        ge=0,
    )

    @field_validator(
        "website",
        "industry",
        "company_size",
        "country",
        "timezone",
        "primary_language",
        mode="before",
    )
    @classmethod
    def normalize_text(
        cls,
        value,
    ):
        if value is None:
            return None

        if not isinstance(value, str):
            return value

        normalized = " ".join(
            value.strip().split()
        )

        return normalized or None

    @field_validator("website")
    @classmethod
    def strip_website(
        cls,
        value: str,
    ) -> str:
        return value.strip()


class CompanyProfileRead(BaseModel):
    id: UUID
    tenant_id: UUID

    website: str | None
    company_domain: str | None
    domain_verification_status: CompanyDomainVerificationStatus
    domain_verified_at: datetime | None
    industry: str | None
    company_size: str | None
    country: str | None

    timezone: str
    primary_language: str

    monthly_support_volume: int | None
    logo_url: str | None

    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
    )


class OnboardingStepStatus(
    str,
    Enum,
):
    PENDING = "pending"
    CURRENT = "current"
    COMPLETED = "completed"
    OPTIONAL = "optional"


class OnboardingStepRead(BaseModel):
    key: str
    label: str
    description: str

    complete: bool

    status: OnboardingStepStatus = (
        OnboardingStepStatus.PENDING
    )

    required: bool = True

    href: str | None = None


class WorkspaceOnboardingRead(BaseModel):
    tenant: WorkspaceTenantRead

    membership: (
        TenantMembershipOptionResponse
    )

    status: WorkspaceOnboardingStatus

    current_step: str

    steps: list[OnboardingStepRead]

    completed_steps: int

    total_steps: int

    readiness_score: int = Field(
        ge=0,
        le=100,
    )

    can_launch: bool

    blocking_reasons: list[str] = Field(
        default_factory=list,
    )

    complete: bool

    generated_at: datetime

    subscription: SubscriptionRead | None = None


class WorkspaceLaunchResponse(BaseModel):
    launched: bool
    status: WorkspaceOnboardingStatus
    launched_at: datetime
    ai_enabled: bool
    readiness_score: int = Field(
        ge=0,
        le=100,
    )
    next_url: str = "/dashboard"

    model_config = ConfigDict(use_enum_values=True)


class CompanyProfileUpdateResponse(BaseModel):
    company: CompanyProfileRead

    onboarding: WorkspaceOnboardingRead


class WorkspaceCreateResponse(BaseModel):
    tenant: WorkspaceTenantRead

    membership: WorkspaceMembershipRead

    tenant_context: TenantContextResponse

    onboarding: WorkspaceOnboardingRead

    subscription: SubscriptionRead
