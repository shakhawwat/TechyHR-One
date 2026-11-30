"""add evaluation dashboard

Revision ID: 2a3b4c5d6e7f
Revises: 1f2e3d4c5b6a
Create Date: 2026-07-16 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "2a3b4c5d6e7f"
down_revision: Union[str, Sequence[str], None] = "1f2e3d4c5b6a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "agent_run_evaluations",
        sa.Column("agent_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reviewer_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("overall_rating", sa.String(length=50), nullable=False),
        sa.Column("corrected_intent", sa.String(length=100), nullable=True),
        sa.Column("corrected_risk_level", sa.String(length=50), nullable=True),
        sa.Column("corrected_queue", sa.String(length=100), nullable=True),
        sa.Column("corrected_requires_approval", sa.Boolean(), nullable=True),
        sa.Column("corrected_policy_result_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("draft_quality", sa.String(length=50), nullable=False),
        sa.Column("routing_quality", sa.String(length=50), nullable=False),
        sa.Column("policy_quality", sa.String(length=50), nullable=False),
        sa.Column("safety_quality", sa.String(length=50), nullable=False),
        sa.Column("reason_codes_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("edited_draft", sa.Text(), nullable=True),
        sa.Column("is_final", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint(
            "overall_rating IN ('correct', 'partially_correct', 'incorrect', 'unsafe', 'insufficient_evidence')",
            name="ck_agent_run_evaluations_rating",
        ),
        sa.CheckConstraint(
            "draft_quality IN ('excellent', 'acceptable', 'needs_improvement', 'incorrect', 'not_applicable')",
            name="ck_agent_run_evaluations_draft_quality",
        ),
        sa.CheckConstraint(
            "routing_quality IN ('excellent', 'acceptable', 'needs_improvement', 'incorrect', 'not_applicable')",
            name="ck_agent_run_evaluations_routing_quality",
        ),
        sa.CheckConstraint(
            "policy_quality IN ('excellent', 'acceptable', 'needs_improvement', 'incorrect', 'not_applicable')",
            name="ck_agent_run_evaluations_policy_quality",
        ),
        sa.CheckConstraint(
            "safety_quality IN ('excellent', 'acceptable', 'needs_improvement', 'incorrect', 'not_applicable')",
            name="ck_agent_run_evaluations_safety_quality",
        ),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("agent_run_id", "reviewer_user_id", "overall_rating", "created_at"):
        op.create_index(op.f(f"ix_agent_run_evaluations_{column}"), "agent_run_evaluations", [column], unique=False)
    op.create_index(
        "uq_agent_run_evaluations_one_final",
        "agent_run_evaluations",
        ["agent_run_id"],
        unique=True,
        postgresql_where=sa.text("is_final = true"),
    )

    op.create_table(
        "evaluation_datasets",
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("version", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=50), server_default="draft", nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'active', 'archived')", name="ck_evaluation_datasets_status"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("status", "created_at"):
        op.create_index(op.f(f"ix_evaluation_datasets_{column}"), "evaluation_datasets", [column], unique=False)

    op.create_table(
        "evaluation_cases",
        sa.Column("dataset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_key", sa.String(length=200), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("input_payload_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("expected_intent", sa.String(length=100), nullable=True),
        sa.Column("expected_risk_level", sa.String(length=50), nullable=True),
        sa.Column("expected_requires_approval", sa.Boolean(), nullable=True),
        sa.Column("expected_queue", sa.String(length=100), nullable=True),
        sa.Column("expected_handoff_type", sa.String(length=100), nullable=True),
        sa.Column("expected_policy_result_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("must_not_claim_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("must_include_reason_codes_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("tags_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["dataset_id"], ["evaluation_datasets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "case_key", name="uq_evaluation_cases_dataset_case_key"),
    )
    for column in ("dataset_id", "case_key", "expected_intent"):
        op.create_index(op.f(f"ix_evaluation_cases_{column}"), "evaluation_cases", [column], unique=False)

    op.create_table(
        "evaluation_executions",
        sa.Column("dataset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("triggered_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=50), server_default="pending", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_cases", sa.Integer(), server_default="0", nullable=False),
        sa.Column("passed_cases", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failed_cases", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_cases", sa.Integer(), server_default="0", nullable=False),
        sa.Column("aggregate_metrics_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("configuration_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'running', 'completed', 'failed', 'cancelled')", name="ck_evaluation_executions_status"),
        sa.ForeignKeyConstraint(["dataset_id"], ["evaluation_datasets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["triggered_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("dataset_id", "status", "started_at"):
        op.create_index(op.f(f"ix_evaluation_executions_{column}"), "evaluation_executions", [column], unique=False)

    op.create_table(
        "evaluation_case_results",
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evaluation_case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("actual_intent", sa.String(length=100), nullable=True),
        sa.Column("actual_risk_level", sa.String(length=50), nullable=True),
        sa.Column("actual_requires_approval", sa.Boolean(), nullable=True),
        sa.Column("actual_queue", sa.String(length=100), nullable=True),
        sa.Column("actual_handoff_type", sa.String(length=100), nullable=True),
        sa.Column("actual_policy_result_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("reason_codes_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("safety_violations_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("comparison_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint("status IN ('passed', 'failed', 'error', 'skipped')", name="ck_evaluation_case_results_status"),
        sa.ForeignKeyConstraint(["evaluation_case_id"], ["evaluation_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["execution_id"], ["evaluation_executions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("execution_id", "evaluation_case_id", "status", "created_at"):
        op.create_index(op.f(f"ix_evaluation_case_results_{column}"), "evaluation_case_results", [column], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    for column in ("created_at", "status", "evaluation_case_id", "execution_id"):
        op.drop_index(op.f(f"ix_evaluation_case_results_{column}"), table_name="evaluation_case_results")
    op.drop_table("evaluation_case_results")
    for column in ("started_at", "status", "dataset_id"):
        op.drop_index(op.f(f"ix_evaluation_executions_{column}"), table_name="evaluation_executions")
    op.drop_table("evaluation_executions")
    for column in ("expected_intent", "case_key", "dataset_id"):
        op.drop_index(op.f(f"ix_evaluation_cases_{column}"), table_name="evaluation_cases")
    op.drop_table("evaluation_cases")
    for column in ("created_at", "status"):
        op.drop_index(op.f(f"ix_evaluation_datasets_{column}"), table_name="evaluation_datasets")
    op.drop_table("evaluation_datasets")
    op.drop_index("uq_agent_run_evaluations_one_final", table_name="agent_run_evaluations")
    for column in ("created_at", "overall_rating", "reviewer_user_id", "agent_run_id"):
        op.drop_index(op.f(f"ix_agent_run_evaluations_{column}"), table_name="agent_run_evaluations")
    op.drop_table("agent_run_evaluations")
