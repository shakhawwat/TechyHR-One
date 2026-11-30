import enum
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Enum, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.customer import Customer
    from app.models.message import Message
    from app.models.platform_access import PlatformAccess
    from app.models.tenant import TenantMembership
    from app.models.ticket import Ticket


class UserRole(str, enum.Enum):
    CUSTOMER = "customer"
    SUPPORT_AGENT = "support_agent"
    SUPERVISOR = "supervisor"
    ADMINISTRATOR = "administrator"


class UserIdentityKind(str, enum.Enum):
    CUSTOMER = "customer"
    STAFF = "staff"
    PLATFORM = "platform"


class UserAuthProvider(str, enum.Enum):
    LEGACY_PASSWORD = "legacy_password"
    FIREBASE = "firebase"
    CUSTOMER_PORTAL = "customer_portal"


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(
        String(320),
        unique=True,
        nullable=False,
        index=True,
    )

    firebase_uid: Mapped[str | None] = mapped_column(
        String(128),
        unique=True,
        nullable=True,
        index=True,
    )

    hashed_password: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    full_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    role: Mapped[UserRole] = mapped_column(
        Enum(
            UserRole,
            name="user_role",
            values_callable=lambda enum_class: [
                member.value for member in enum_class
            ],
        ),
        nullable=False,
        default=UserRole.CUSTOMER,
        server_default=UserRole.CUSTOMER.value,
    )

    identity_kind: Mapped[UserIdentityKind] = mapped_column(
        Enum(
            UserIdentityKind,
            name="user_identity_kind",
            values_callable=lambda enum_class: [
                member.value for member in enum_class
            ],
        ),
        nullable=False,
        default=UserIdentityKind.CUSTOMER,
        server_default=UserIdentityKind.CUSTOMER.value,
        index=True,
    )

    auth_provider: Mapped[UserAuthProvider] = mapped_column(
        Enum(
            UserAuthProvider,
            name="user_auth_provider",
            values_callable=lambda enum_class: [
                member.value for member in enum_class
            ],
        ),
        nullable=False,
        default=UserAuthProvider.LEGACY_PASSWORD,
        server_default=UserAuthProvider.LEGACY_PASSWORD.value,
        index=True,
    )

    password_login_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    customer_profiles: Mapped[list["Customer"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    assigned_tickets: Mapped[list["Ticket"]] = relationship(
        back_populates="assigned_to",
        foreign_keys="Ticket.assigned_to_id",
    )

    messages: Mapped[list["Message"]] = relationship(
        back_populates="sender",
        foreign_keys="Message.sender_id",
    )

    tenant_memberships: Mapped[list["TenantMembership"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    platform_access: Mapped["PlatformAccess | None"] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )
