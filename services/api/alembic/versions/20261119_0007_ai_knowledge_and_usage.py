"""Add approved tenant knowledge and AI provider usage.

Revision ID: 20261119_0007
Revises: 20261119_0006
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "20261119_0007"
down_revision: str | None = "20261119_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_knowledge_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("approved", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("char_length(content) BETWEEN 1 AND 4000", name="ai_knowledge_content_size"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_ai_knowledge_tenant", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_ai_knowledge_items"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_ai_knowledge_tenant_id"),
    )
    op.create_index(
        "ix_ai_knowledge_tenant_active",
        "ai_knowledge_items",
        ["tenant_id", "approved", "active", "updated_at"],
    )
    op.execute("GRANT SELECT ON ai_knowledge_items TO techyhr_runtime")
    op.execute("ALTER TABLE ai_knowledge_items ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_knowledge_items FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY ai_knowledge_items_tenant_isolation ON ai_knowledge_items
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    """)

    for name, type_ in (
        ("provider", sa.String(32)),
        ("model", sa.String(128)),
        ("prompt_tokens", sa.Integer()),
        ("completion_tokens", sa.Integer()),
        ("total_tokens", sa.Integer()),
        ("latency_ms", sa.Integer()),
        ("estimated_cost_usd", sa.Numeric(12, 8)),
    ):
        op.add_column("ai_agent_decisions", sa.Column(name, type_, nullable=True))
    op.create_check_constraint(
        "ck_ai_agent_decisions_ai_usage_nonnegative",
        "ai_agent_decisions",
        "prompt_tokens >= 0 AND completion_tokens >= 0 AND total_tokens >= 0 AND latency_ms >= 0 AND estimated_cost_usd >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_ai_agent_decisions_ai_usage_nonnegative", "ai_agent_decisions", type_="check")
    for name in ("estimated_cost_usd", "latency_ms", "total_tokens", "completion_tokens", "prompt_tokens", "model", "provider"):
        op.drop_column("ai_agent_decisions", name)
    op.drop_table("ai_knowledge_items")
