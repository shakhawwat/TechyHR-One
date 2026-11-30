"""Add tenant-secured messaging and WhatsApp persistence.

Revision ID: 20261119_0004
Revises: 20261119_0003
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "20261119_0004"
down_revision: str | None = "20261119_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "messaging_channel_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("external_account_id", sa.String(255), nullable=False),
        sa.Column("business_account_id", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("channel IN ('whatsapp')", name="ck_messaging_channel_accounts_messaging_account_channel"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_messaging_channel_accounts_tenant_id_tenants", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_messaging_channel_accounts"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_messaging_account_tenant_id"),
        sa.UniqueConstraint("channel", "external_account_id", name="uq_messaging_external_account"),
    )
    op.create_index("ix_messaging_accounts_tenant_channel", "messaging_channel_accounts", ["tenant_id", "channel"])

    op.create_table(
        "customer_conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("channel_account_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("external_participant_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), server_default="open", nullable=False),
        sa.Column("assigned_agent_id", sa.Uuid(), nullable=True),
        sa.Column("last_customer_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_message_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("channel IN ('whatsapp')", name="ck_customer_conversations_conversation_channel"),
        sa.CheckConstraint("status IN ('open', 'pending', 'resolved', 'closed')", name="ck_customer_conversations_conversation_status"),
        sa.CheckConstraint("external_participant_id ~ '^[0-9]{6,20}$'", name="ck_customer_conversations_conversation_whatsapp_participant"),
        sa.ForeignKeyConstraint(["tenant_id", "channel_account_id"], ["messaging_channel_accounts.tenant_id", "messaging_channel_accounts.id"], name="fk_conversation_tenant_channel_account", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tenant_id", "assigned_agent_id"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"], name="fk_conversation_tenant_assigned_agent", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_customer_conversations"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_conversation_tenant_id"),
    )
    op.create_index("ix_conversations_tenant_status_updated", "customer_conversations", ["tenant_id", "status", "updated_at"])
    op.create_index("ix_conversations_tenant_assignee", "customer_conversations", ["tenant_id", "assigned_agent_id"])
    op.create_index("uq_conversations_channel_participant", "customer_conversations", ["tenant_id", "channel_account_id", "external_participant_id"], unique=True)

    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("direction", sa.String(16), nullable=False),
        sa.Column("message_type", sa.String(16), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("provider_message_id", sa.String(255), nullable=True),
        sa.Column("client_message_id", sa.String(255), nullable=True),
        sa.Column("delivery_status", sa.String(16), nullable=False),
        sa.Column("provider_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.CheckConstraint("direction IN ('incoming', 'outgoing')", name="ck_conversation_messages_message_direction"),
        sa.CheckConstraint("message_type IN ('text', 'template', 'system')", name="ck_conversation_messages_message_type"),
        sa.CheckConstraint("delivery_status IN ('received', 'queued', 'sent', 'delivered', 'read', 'failed')", name="ck_conversation_messages_message_delivery_status"),
        sa.CheckConstraint("body IS NULL OR char_length(body) <= 4096", name="ck_conversation_messages_message_body_size"),
        sa.ForeignKeyConstraint(["tenant_id", "conversation_id"], ["customer_conversations.tenant_id", "customer_conversations.id"], name="fk_message_tenant_conversation", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_conversation_messages"),
    )
    op.create_index("ix_messages_tenant_conversation_time", "conversation_messages", ["tenant_id", "conversation_id", "occurred_at"])
    op.create_index("uq_messages_provider_id", "conversation_messages", ["tenant_id", "provider_message_id"], unique=True, postgresql_where=sa.text("provider_message_id IS NOT NULL"))
    op.create_index("uq_messages_client_id", "conversation_messages", ["tenant_id", "client_message_id"], unique=True, postgresql_where=sa.text("client_message_id IS NOT NULL"))

    op.create_table(
        "messaging_webhook_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("deduplication_key", sa.String(64), nullable=False),
        sa.Column("event_kind", sa.String(32), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_messaging_webhook_events_tenant_id_tenants", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_messaging_webhook_events"),
        sa.UniqueConstraint("tenant_id", "deduplication_key", name="uq_webhook_tenant_dedup"),
    )
    op.create_index("ix_webhook_events_tenant_received", "messaging_webhook_events", ["tenant_id", "received_at"])

    tables = ("messaging_channel_accounts", "customer_conversations", "conversation_messages", "messaging_webhook_events")
    op.execute("GRANT SELECT, INSERT, UPDATE ON messaging_channel_accounts, customer_conversations, conversation_messages TO techyhr_runtime")
    op.execute("GRANT SELECT, INSERT ON messaging_webhook_events TO techyhr_runtime")
    for table in tables:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            """
        )

    op.execute(
        """
        CREATE FUNCTION resolve_whatsapp_tenant(p_phone_number_id text)
        RETURNS uuid
        LANGUAGE sql
        SECURITY DEFINER
        STABLE
        SET search_path = pg_catalog, public
        SET row_security = off
        AS $$
          SELECT tenant_id
          FROM public.messaging_channel_accounts
          WHERE channel = 'whatsapp' AND external_account_id = p_phone_number_id
          LIMIT 1
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION resolve_whatsapp_tenant(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION resolve_whatsapp_tenant(text) TO techyhr_runtime")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS resolve_whatsapp_tenant(text)")
    op.drop_table("messaging_webhook_events")
    op.drop_table("conversation_messages")
    op.drop_table("customer_conversations")
    op.drop_table("messaging_channel_accounts")
