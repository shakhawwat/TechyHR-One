"""Add knowledge review, draft approval, and AI handoff state.

Revision ID: 20261119_0008
Revises: 20261119_0007
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "20261119_0008"
down_revision: str | None = "20261119_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("ai_knowledge_items", sa.Column("approval_status", sa.String(16), server_default="draft", nullable=False))
    op.add_column("ai_knowledge_items", sa.Column("source_reference", sa.String(500), server_default="legacy:phase3", nullable=False))
    op.add_column("ai_knowledge_items", sa.Column("version", sa.Integer(), server_default="1", nullable=False))
    op.add_column("ai_knowledge_items", sa.Column("approved_by", sa.Uuid(), nullable=True))
    op.add_column("ai_knowledge_items", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        "fk_ai_knowledge_approver", "ai_knowledge_items", "tenant_memberships",
        ["tenant_id", "approved_by"], ["tenant_id", "user_id"], ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_ai_knowledge_approval_status", "ai_knowledge_items",
        "approval_status IN ('draft','approved','rejected')",
    )
    op.create_check_constraint("ck_ai_knowledge_version", "ai_knowledge_items", "version >= 1")
    op.create_unique_constraint(
        "uq_ai_knowledge_tenant_source", "ai_knowledge_items",
        ["tenant_id", "source_reference"],
    )
    op.execute("""
        UPDATE ai_knowledge_items
        SET approval_status=CASE WHEN approved THEN 'approved' ELSE 'draft' END,
            approved_at=CASE WHEN approved THEN updated_at ELSE NULL END,
            source_reference='legacy:phase3:' || id::text
    """)
    op.alter_column("ai_knowledge_items", "source_reference", server_default=None)
    op.execute("GRANT INSERT, UPDATE ON ai_knowledge_items TO techyhr_runtime")

    op.add_column("ai_reply_drafts", sa.Column("version", sa.Integer(), server_default="1", nullable=False))
    op.add_column("ai_reply_drafts", sa.Column("reviewed_by", sa.Uuid(), nullable=True))
    op.add_column("ai_reply_drafts", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("ai_reply_drafts", sa.Column("review_reason_code", sa.String(64), nullable=True))
    op.create_foreign_key(
        "fk_ai_draft_reviewer", "ai_reply_drafts", "tenant_memberships",
        ["tenant_id", "reviewed_by"], ["tenant_id", "user_id"], ondelete="RESTRICT",
    )
    op.drop_constraint("ai_draft_approval_status", "ai_reply_drafts", type_="check")
    op.create_check_constraint(
        "ai_draft_approval_status", "ai_reply_drafts",
        "approval_status IN ('pending','approved','rejected','regeneration_requested','escalated','not_applicable')",
    )
    op.create_check_constraint("ck_ai_draft_version", "ai_reply_drafts", "version >= 1")
    op.execute("GRANT UPDATE ON ai_agent_decisions TO techyhr_runtime")

    op.add_column("customer_conversations", sa.Column("ai_paused", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("customer_conversations", sa.Column("ai_pause_reason_code", sa.String(64), nullable=True))
    op.add_column("customer_conversations", sa.Column("summary", sa.Text(), nullable=True))
    op.add_column("customer_conversations", sa.Column("summary_version", sa.Integer(), server_default="0", nullable=False))
    op.add_column("customer_conversations", sa.Column("summary_updated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "ck_conversation_summary_size", "customer_conversations",
        "summary IS NULL OR char_length(summary) <= 4000",
    )
    op.create_check_constraint("ck_conversation_summary_version", "customer_conversations", "summary_version >= 0")


def downgrade() -> None:
    op.drop_constraint("ck_conversation_summary_version", "customer_conversations", type_="check")
    op.drop_constraint("ck_conversation_summary_size", "customer_conversations", type_="check")
    for name in ("summary_updated_at", "summary_version", "summary", "ai_pause_reason_code", "ai_paused"):
        op.drop_column("customer_conversations", name)
    op.drop_constraint("ck_ai_draft_version", "ai_reply_drafts", type_="check")
    op.drop_constraint("ai_draft_approval_status", "ai_reply_drafts", type_="check")
    op.create_check_constraint(
        "ai_draft_approval_status", "ai_reply_drafts",
        "approval_status IN ('pending','approved','rejected','not_applicable')",
    )
    op.drop_constraint("fk_ai_draft_reviewer", "ai_reply_drafts", type_="foreignkey")
    for name in ("review_reason_code", "reviewed_at", "reviewed_by", "version"):
        op.drop_column("ai_reply_drafts", name)
    op.drop_constraint("uq_ai_knowledge_tenant_source", "ai_knowledge_items", type_="unique")
    op.drop_constraint("ck_ai_knowledge_version", "ai_knowledge_items", type_="check")
    op.drop_constraint("ck_ai_knowledge_approval_status", "ai_knowledge_items", type_="check")
    op.drop_constraint("fk_ai_knowledge_approver", "ai_knowledge_items", type_="foreignkey")
    for name in ("approved_at", "approved_by", "version", "source_reference", "approval_status"):
        op.drop_column("ai_knowledge_items", name)
