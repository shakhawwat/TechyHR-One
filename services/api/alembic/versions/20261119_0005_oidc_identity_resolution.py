"""Add constrained OIDC identity resolution for the runtime role.

Revision ID: 20261119_0005
Revises: 20261119_0004
"""
from collections.abc import Sequence

from alembic import op

revision: str = "20261119_0005"
down_revision: str | None = "20261119_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION resolve_authenticated_user(p_external_subject text)
        RETURNS uuid
        LANGUAGE sql
        SECURITY DEFINER
        STABLE
        SET search_path = pg_catalog, public
        SET row_security = off
        AS $$
          SELECT id
          FROM public.users
          WHERE external_subject = p_external_subject AND status = 'active'
          LIMIT 1
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION resolve_authenticated_user(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION resolve_authenticated_user(text) TO techyhr_runtime")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS resolve_authenticated_user(text)")
