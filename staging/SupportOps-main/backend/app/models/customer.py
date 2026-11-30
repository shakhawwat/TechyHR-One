import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.customer_feedback import CustomerFeedback
    from app.models.order import Order
    from app.models.tenant import Tenant
    from app.models.ticket import Ticket
    from app.models.user import User


class Customer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            name="uq_customers_tenant_user",
        ),
        UniqueConstraint(
            "tenant_id",
            "external_customer_id",
            name="uq_customers_tenant_external_customer_id",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
        server_default=text("'00000000-0000-0000-0000-000000000001'::uuid"),
        index=True,
    )

    external_customer_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    phone: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )

    risk_flag: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    user: Mapped["User"] = relationship(
        back_populates="customer_profiles",
    )

    tenant: Mapped["Tenant"] = relationship(
        back_populates="customers",
    )

    orders: Mapped[list["Order"]] = relationship(
        back_populates="customer",
    )

    tickets: Mapped[list["Ticket"]] = relationship(
        back_populates="customer",
    )

    feedback: Mapped[list["CustomerFeedback"]] = relationship(
        "CustomerFeedback",
        back_populates="customer",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
