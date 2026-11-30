import enum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Enum,
    ForeignKey,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.core.base import Base
from app.models.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.ai_control import (
        HandoffPolicy,
        WorkspaceAIActionPolicy,
        WorkspaceAISettings,
    )
    from app.models.company_profile import CompanyProfile
    from app.models.customer import Customer
    from app.models.knowledge_document import KnowledgeDocument
    from app.models.order import Order
    from app.models.subscription import Subscription
    from app.models.support_channel import SupportChannel
    from app.models.support_agent import SupportAgentProfile
    from app.models.support_queue import SupportQueue
    from app.models.ticket import Ticket
    from app.models.user import User
    from app.models.workspace_onboarding import WorkspaceOnboarding


LEGACY_TENANT_ID = uuid.UUID(
    "00000000-0000-0000-0000-000000000001"
)

LEGACY_TENANT_NAME = (
    "SupportOps Legacy Workspace"
)

LEGACY_TENANT_SLUG = (
    "supportops-legacy"
)


class TenantStatus(
    str,
    enum.Enum,
):
    ACTIVE = "active"
    INACTIVE = "inactive"


class TenantMembershipRole(
    str,
    enum.Enum,
):
    CUSTOMER = "customer"
    SUPPORT_AGENT = "support_agent"
    SUPERVISOR = "supervisor"
    ADMINISTRATOR = "administrator"


class Tenant(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    __tablename__ = "tenants"

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    slug: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
        index=True,
    )

    status: Mapped[
        TenantStatus
    ] = mapped_column(
        Enum(
            TenantStatus,
            name="tenant_status",
            values_callable=lambda enum_class: [
                member.value
                for member in enum_class
            ],
        ),
        nullable=False,
        default=TenantStatus.ACTIVE,
        server_default=TenantStatus.ACTIVE.value,
        index=True,
    )

    ai_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        index=True,
    )

    # ------------------------------------------------------------------
    # Memberships
    # ------------------------------------------------------------------

    memberships: Mapped[
        list["TenantMembership"]
    ] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    # ------------------------------------------------------------------
    # Company onboarding
    # ------------------------------------------------------------------

    company_profile: Mapped[
        "CompanyProfile | None"
    ] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )

    onboarding: Mapped[
        "WorkspaceOnboarding | None"
    ] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )

    subscription: Mapped[
        "Subscription | None"
    ] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )

    ai_settings: Mapped[
        "WorkspaceAISettings | None"
    ] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )

    ai_action_policies: Mapped[
        list["WorkspaceAIActionPolicy"]
    ] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    handoff_policy: Mapped[
        "HandoffPolicy | None"
    ] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )

    # ------------------------------------------------------------------
    # Customer / commerce
    # ------------------------------------------------------------------

    customers: Mapped[
        list["Customer"]
    ] = relationship(
        back_populates="tenant",
    )

    orders: Mapped[
        list["Order"]
    ] = relationship(
        back_populates="tenant",
    )

    # ------------------------------------------------------------------
    # Support operations
    # ------------------------------------------------------------------

    tickets: Mapped[
        list["Ticket"]
    ] = relationship(
        back_populates="tenant",
    )

    support_queues: Mapped[
        list["SupportQueue"]
    ] = relationship(
        back_populates="tenant",
    )

    support_channels: Mapped[
        list["SupportChannel"]
    ] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    support_agent_profiles: Mapped[
        list["SupportAgentProfile"]
    ] = relationship(
        back_populates="tenant",
    )

    # ------------------------------------------------------------------
    # Knowledge
    # ------------------------------------------------------------------

    knowledge_documents: Mapped[
        list["KnowledgeDocument"]
    ] = relationship(
        back_populates="tenant",
    )


class TenantMembership(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    __tablename__ = (
        "tenant_memberships"
    )

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            name=(
                "uq_tenant_memberships_"
                "tenant_user"
            ),
        ),
    )

    tenant_id: Mapped[
        uuid.UUID
    ] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "tenants.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    user_id: Mapped[
        uuid.UUID
    ] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    role: Mapped[
        TenantMembershipRole
    ] = mapped_column(
        Enum(
            TenantMembershipRole,
            name="tenant_membership_role",
            values_callable=lambda enum_class: [
                member.value
                for member in enum_class
            ],
        ),
        nullable=False,
        index=True,
    )

    is_active: Mapped[
        bool
    ] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text(
            "true"
        ),
        index=True,
    )

    tenant: Mapped[
        "Tenant"
    ] = relationship(
        back_populates="memberships",
    )

    user: Mapped[
        "User"
    ] = relationship(
        back_populates="tenant_memberships",
    )
