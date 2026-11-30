import os
from uuid import UUID, uuid4

import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.security import (
    AuthenticatedIdentity,
    TenantAccessDeniedError,
    set_tenant_context,
)
from app.db.session import SessionFactory


TENANT_A = UUID("10000000-0000-0000-0000-000000000001")
TENANT_B = UUID("20000000-0000-0000-0000-000000000002")
USER_ACTIVE = UUID("30000000-0000-0000-0000-000000000003")
USER_INACTIVE = UUID("40000000-0000-0000-0000-000000000004")


@pytest.fixture(scope="module", autouse=True)
async def seed_foundation() -> None:
    connection = await asyncpg.connect(os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", ""))
    try:
        await connection.execute(
            """
            INSERT INTO tenants (id, slug, name, status) VALUES
              ($1, 'tenant-a-test', 'Tenant A', 'active'),
              ($2, 'tenant-b-test', 'Tenant B', 'active')
            ON CONFLICT (id) DO NOTHING
            """,
            TENANT_A, TENANT_B,
        )
        await connection.execute(
            """
            INSERT INTO users (id, external_subject, status) VALUES
              ($1, 'test-active', 'active'),
              ($2, 'test-inactive', 'active')
            ON CONFLICT (id) DO NOTHING
            """,
            USER_ACTIVE, USER_INACTIVE,
        )
        await connection.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        await connection.execute(
            """
            INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status)
            VALUES ($1, $2, $3, 'member', 'active'),
                   ($4, $2, $5, 'member', 'inactive')
            ON CONFLICT (tenant_id, user_id) DO NOTHING
            """,
            uuid4(), TENANT_A, USER_ACTIVE, uuid4(), USER_INACTIVE,
        )
        await connection.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_B))
        await connection.execute(
            """
            INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status)
            VALUES ($1, $2, $3, 'member', 'active')
            ON CONFLICT (tenant_id, user_id) DO NOTHING
            """,
            uuid4(), TENANT_B, USER_ACTIVE,
        )
    finally:
        await connection.close()


async def visible_tenants(connection: AsyncConnection) -> list[UUID]:
    result = await connection.execute(
        text("SELECT tenant_id FROM tenant_memberships ORDER BY tenant_id")
    )
    return list(result.scalars())


@pytest.mark.asyncio
async def test_missing_context_denies_tenant_rows(runtime_connection: AsyncConnection) -> None:
    async with runtime_connection.begin():
        assert await visible_tenants(runtime_connection) == []
        assert await runtime_connection.scalar(text("SELECT count(*) FROM tenants")) == 0


@pytest.mark.asyncio
async def test_tenant_can_only_see_own_rows(runtime_connection: AsyncConnection) -> None:
    async with runtime_connection.begin():
        await runtime_connection.execute(
            text("SELECT set_config('app.tenant_id', :tenant, true)"), {"tenant": str(TENANT_A)}
        )
        assert set(await visible_tenants(runtime_connection)) == {TENANT_A}
        assert await runtime_connection.scalar(text("SELECT count(*) FROM tenants")) == 1


@pytest.mark.asyncio
async def test_runtime_role_cannot_read_global_users(runtime_connection: AsyncConnection) -> None:
    with pytest.raises(Exception, match="permission denied"):
        await runtime_connection.execute(text("SELECT * FROM users"))


@pytest.mark.asyncio
async def test_cross_tenant_insert_is_rejected(runtime_connection: AsyncConnection) -> None:
    with pytest.raises(Exception, match="row-level security"):
        async with runtime_connection.begin():
            await runtime_connection.execute(
                text("SELECT set_config('app.tenant_id', :tenant, true)"), {"tenant": str(TENANT_A)}
            )
            await runtime_connection.execute(
                text("""
                    INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status)
                    VALUES (:id, :other_tenant, :user_id, 'member', 'active')
                """),
                {"id": uuid4(), "other_tenant": TENANT_B, "user_id": USER_INACTIVE},
            )


@pytest.mark.asyncio
async def test_context_does_not_leak_after_transaction(runtime_connection: AsyncConnection) -> None:
    async with runtime_connection.begin():
        await runtime_connection.execute(
            text("SELECT set_config('app.tenant_id', :tenant, true)"), {"tenant": str(TENANT_A)}
        )
        assert await visible_tenants(runtime_connection)
    async with runtime_connection.begin():
        assert await visible_tenants(runtime_connection) == []


@pytest.mark.asyncio
async def test_runtime_role_cannot_bypass_rls(runtime_connection: AsyncConnection) -> None:
    result = await runtime_connection.execute(
        text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
    )
    assert result.one() == (False, False)
    owner = await runtime_connection.scalar(
        text("SELECT tableowner = current_user FROM pg_tables WHERE tablename = 'tenant_memberships'")
    )
    assert owner is False


@pytest.mark.asyncio
async def test_active_membership_authorizes_context() -> None:
    identity = AuthenticatedIdentity(subject="test-active", user_id=USER_ACTIVE)
    async with SessionFactory.begin() as session:
        await set_tenant_context(session, tenant_id=TENANT_A, identity=identity)
        count = await session.scalar(text("SELECT count(*) FROM tenant_memberships"))
        assert count == 2


@pytest.mark.asyncio
async def test_inactive_membership_denies_context() -> None:
    identity = AuthenticatedIdentity(subject="test-inactive", user_id=USER_INACTIVE)
    async with SessionFactory.begin() as session:
        with pytest.raises(TenantAccessDeniedError):
            await set_tenant_context(session, tenant_id=TENANT_A, identity=identity)
        assert await session.scalar(text("SELECT count(*) FROM tenant_memberships")) == 0
