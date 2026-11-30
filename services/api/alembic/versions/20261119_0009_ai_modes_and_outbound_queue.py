"""Add tenant AI modes and idempotent outbound delivery queue.

Revision ID: 20261119_0009
Revises: 20261119_0008
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261119_0009"
down_revision: str | None = "20261119_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint("uq_ai_draft_tenant_id", "ai_reply_drafts", ["tenant_id", "id"])
    op.add_column(
        "ai_reply_drafts",
        sa.Column("grounded_knowledge_ids", postgresql.ARRAY(sa.Uuid()), server_default="{}", nullable=False),
    )

    op.create_table(
        "tenant_ai_settings",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(16), server_default="suggest", nullable=False),
        sa.Column("auto_outbound_authorized", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("mode IN ('off','suggest','auto')", name="ck_tenant_ai_mode"),
        sa.CheckConstraint("version >= 1", name="ck_tenant_ai_settings_version"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_tenant_ai_settings_tenant", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "updated_by"],
            ["tenant_memberships.tenant_id", "tenant_memberships.user_id"],
            name="fk_tenant_ai_settings_updater", ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("tenant_id", name="pk_tenant_ai_settings"),
    )
    op.execute("""
        INSERT INTO tenant_ai_settings (tenant_id,mode,auto_outbound_authorized)
        SELECT id,'suggest',false FROM tenants ON CONFLICT DO NOTHING
    """)

    op.create_table(
        "whatsapp_outbound_deliveries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("draft_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("incoming_message_id", sa.Uuid(), nullable=False),
        sa.Column("outgoing_message_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("automatic", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("status", sa.String(24), server_default="queued", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("maximum_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claimed_by", sa.String(128), nullable=True),
        sa.Column("authorized_by", sa.Uuid(), nullable=True),
        sa.Column("authorized_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("provider_message_id", sa.String(255), nullable=True),
        sa.Column("provider_acceptance", sa.String(16), nullable=True),
        sa.Column("last_error_code", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued','processing','retry','sent','failed','ambiguous','cancelled')",
            name="ck_whatsapp_delivery_status",
        ),
        sa.CheckConstraint("attempt_count BETWEEN 0 AND maximum_attempts", name="ck_whatsapp_delivery_attempts"),
        sa.CheckConstraint("maximum_attempts BETWEEN 1 AND 10", name="ck_whatsapp_delivery_max_attempts"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "draft_id"], ["ai_reply_drafts.tenant_id", "ai_reply_drafts.id"],
            name="fk_whatsapp_delivery_draft", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "conversation_id", "incoming_message_id"],
            ["conversation_messages.tenant_id", "conversation_messages.conversation_id", "conversation_messages.id"],
            name="fk_whatsapp_delivery_incoming", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "conversation_id", "outgoing_message_id"],
            ["conversation_messages.tenant_id", "conversation_messages.conversation_id", "conversation_messages.id"],
            name="fk_whatsapp_delivery_outgoing", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "authorized_by"],
            ["tenant_memberships.tenant_id", "tenant_memberships.user_id"],
            name="fk_whatsapp_delivery_authorizer", ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_whatsapp_outbound_deliveries"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_whatsapp_delivery_tenant_id"),
        sa.UniqueConstraint("tenant_id", "draft_id", name="uq_whatsapp_delivery_draft"),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_whatsapp_delivery_idempotency"),
        sa.UniqueConstraint("tenant_id", "outgoing_message_id", name="uq_whatsapp_delivery_outgoing"),
    )
    op.create_index(
        "ix_whatsapp_delivery_tenant_claim", "whatsapp_outbound_deliveries",
        ["tenant_id", "status", "available_at", "created_at"],
    )

    for table in ("tenant_ai_settings", "whatsapp_outbound_deliveries"):
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON {table} TO techyhr_runtime")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """)


def downgrade() -> None:
    op.drop_table("whatsapp_outbound_deliveries")
    op.drop_table("tenant_ai_settings")
    op.drop_column("ai_reply_drafts", "grounded_knowledge_ids")
    op.drop_constraint("uq_ai_draft_tenant_id", "ai_reply_drafts", type_="unique")
