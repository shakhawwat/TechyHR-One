import os
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import (
    AuthenticatedIdentity,
    TenantAccessDeniedError,
    set_tenant_context,
)
from voice_service.domain import ActorKind, CallSession, Consent, Language
from voice_service.postgres import (
    CallPersistenceOptions,
    ConcurrentCallUpdateError,
    PostgresVoiceRepository,
)
from voice_service.schemas import CallEventType
from voice_service.states import CallState, InvalidCallTransition


TENANT_A = UUID("51000000-0000-0000-0000-000000000001")
TENANT_B = UUID("52000000-0000-0000-0000-000000000002")
USER_A = UUID("53000000-0000-0000-0000-000000000003")
USER_B = UUID("54000000-0000-0000-0000-000000000004")
USER_INACTIVE = UUID("55000000-0000-0000-0000-000000000005")


@pytest.fixture(scope="module", autouse=True)
async def seed_voice_tenants() -> None:
    connection = await asyncpg.connect(os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", ""))
    try:
        await connection.execute(
            """
            INSERT INTO tenants (id, slug, name, status) VALUES
              ($1, 'voice-tenant-a', 'Voice Tenant A', 'active'),
              ($2, 'voice-tenant-b', 'Voice Tenant B', 'active')
            ON CONFLICT (id) DO NOTHING
            """,
            TENANT_A,
            TENANT_B,
        )
        await connection.execute(
            """
            INSERT INTO users (id, external_subject, status) VALUES
              ($1, 'voice-user-a', 'active'),
              ($2, 'voice-user-b', 'active'),
              ($3, 'voice-user-inactive', 'active')
            ON CONFLICT (id) DO NOTHING
            """,
            USER_A,
            USER_B,
            USER_INACTIVE,
        )
        await connection.execute(
            """
            INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status) VALUES
              ($1, $2, $3, 'member', 'active'),
              ($4, $5, $6, 'member', 'active'),
              ($7, $2, $8, 'member', 'inactive')
            ON CONFLICT (tenant_id, user_id) DO NOTHING
            """,
            uuid4(), TENANT_A, USER_A,
            uuid4(), TENANT_B, USER_B,
            uuid4(), USER_INACTIVE,
        )
    finally:
        await connection.close()


@asynccontextmanager
async def tenant_transaction(tenant_id: UUID, user_id: UUID):
    engine = create_async_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory.begin() as session:
            await set_tenant_context(
                session,
                tenant_id=tenant_id,
                identity=AuthenticatedIdentity(subject=f"test:{user_id}", user_id=user_id),
            )
            yield session
    finally:
        await engine.dispose()


def call(tenant_id: UUID, suffix: str = "caller") -> CallSession:
    return CallSession(
        tenant_id=tenant_id,
        owner_actor_id=suffix,
        owner_kind=ActorKind.EMPLOYEE,
        language=Language.ENGLISH,
        consent=Consent(transcription=True),
    )


@pytest.mark.asyncio
async def test_create_retrieve_events_and_restart_persistence() -> None:
    original = call(TENANT_A, "persistent-owner")
    async with tenant_transaction(TENANT_A, USER_A) as session:
        stored = await PostgresVoiceRepository(session).create(
            original, CallPersistenceOptions(direction="outbound", channel="browser")
        )
        assert stored.version == 1
        assert len(await PostgresVoiceRepository(session).history(original.call_id)) == 1

    async with tenant_transaction(TENANT_A, USER_A) as restarted_session:
        restored = await PostgresVoiceRepository(restarted_session).require(original.call_id)
        assert restored.session.owner_actor_id == "persistent-owner"
        assert restored.session.state is CallState.CREATED


@pytest.mark.asyncio
async def test_valid_lifecycle_cancellation_and_history_persist() -> None:
    original = call(TENANT_A)
    async with tenant_transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        stored = await repository.create(original)
        ringing = await repository.transition(
            original.call_id, CallState.RINGING, expected_version=stored.version
        )
        cancelled = await repository.transition(
            original.call_id, CallState.CANCELLED, expected_version=ringing.call.version
        )
        assert cancelled.call.session.state is CallState.CANCELLED
        assert [event.event_type for event in await repository.history(original.call_id)] == [
            "session.created",
            "session.state_changed",
            "session.state_changed",
        ]


@pytest.mark.asyncio
async def test_transfer_lifecycle_persists() -> None:
    original = call(TENANT_A)
    async with tenant_transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        stored = await repository.create(original)
        ringing = await repository.transition(original.call_id, CallState.RINGING, expected_version=stored.version)
        active = await repository.transition(original.call_id, CallState.ACTIVE, expected_version=ringing.call.version)
        transferring = await repository.transition(
            original.call_id,
            CallState.TRANSFERRING,
            expected_version=active.call.version,
            event_type=CallEventType.HANDOVER_REQUESTED,
            metadata={"target_queue": "human-support"},
        )
        transferred = await repository.transition(
            original.call_id, CallState.TRANSFERRED, expected_version=transferring.call.version
        )
        assert transferred.call.session.state is CallState.TRANSFERRED


@pytest.mark.asyncio
async def test_invalid_transition_is_rejected_without_database_change() -> None:
    original = call(TENANT_A)
    async with tenant_transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        await repository.create(original)
        with pytest.raises(InvalidCallTransition):
            await repository.transition(original.call_id, CallState.ACTIVE, expected_version=1)
        assert (await repository.require(original.call_id)).session.state is CallState.CREATED


@pytest.mark.asyncio
async def test_missing_context_denies_voice_data() -> None:
    engine = create_async_engine(os.environ["DATABASE_URL"])
    try:
        async with engine.begin() as connection:
            assert await connection.scalar(text("SELECT count(*) FROM voice_call_sessions")) == 0
            with pytest.raises(DBAPIError, match="row-level security"):
                await connection.execute(
                    text(
                        """
                        INSERT INTO voice_call_sessions (
                            id, tenant_id, direction, channel, status, initiated_by,
                            initiated_by_kind, language, recording_consent,
                            transcription_consent, version
                        ) VALUES (:id, :tenant, 'inbound', 'browser', 'created',
                                  'actor', 'employee', 'en', false, false, 1)
                        """
                    ),
                    {"id": uuid4(), "tenant": TENANT_A},
                )
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_cross_tenant_reads_and_events_are_hidden() -> None:
    original = call(TENANT_B)
    async with tenant_transaction(TENANT_B, USER_B) as session:
        await PostgresVoiceRepository(session).create(original)
    async with tenant_transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        assert await repository.get(original.call_id) is None
        assert await repository.history(original.call_id) == []


@pytest.mark.asyncio
async def test_cross_tenant_insert_update_and_delete_are_rejected() -> None:
    original = call(TENANT_B)
    async with tenant_transaction(TENANT_B, USER_B) as session:
        await PostgresVoiceRepository(session).create(original)

    async with tenant_transaction(TENANT_A, USER_A) as session:
        with pytest.raises(DBAPIError, match="row-level security"):
            await session.execute(
                text(
                    """
                    INSERT INTO voice_call_sessions (
                        id, tenant_id, direction, channel, status, initiated_by,
                        initiated_by_kind, language, recording_consent,
                        transcription_consent, version
                    ) VALUES (:id, :tenant, 'inbound', 'browser', 'created',
                              'actor', 'employee', 'en', false, false, 1)
                    """
                ),
                {"id": uuid4(), "tenant": TENANT_B},
            )

    async with tenant_transaction(TENANT_A, USER_A) as session:
        updated = await session.execute(
            text("UPDATE voice_call_sessions SET status = 'failed' WHERE id = :id"),
            {"id": original.call_id},
        )
        deleted = await session.execute(
            text("DELETE FROM voice_call_sessions WHERE id = :id"),
            {"id": original.call_id},
        )
        assert updated.rowcount == deleted.rowcount == 0


@pytest.mark.asyncio
async def test_cross_tenant_call_event_association_is_rejected() -> None:
    tenant_b_call = call(TENANT_B)
    async with tenant_transaction(TENANT_B, USER_B) as session:
        await PostgresVoiceRepository(session).create(tenant_b_call)
    async with tenant_transaction(TENANT_A, USER_A) as session:
        with pytest.raises(IntegrityError):
            await session.execute(
                text(
                    """
                    INSERT INTO voice_call_events (id, tenant_id, call_id, event_type, metadata)
                    VALUES (:id, :tenant, :call_id, 'provider.callback', '{}'::jsonb)
                    """
                ),
                {"id": uuid4(), "tenant": TENANT_A, "call_id": tenant_b_call.call_id},
            )


@pytest.mark.asyncio
async def test_runtime_role_and_event_append_only_permissions() -> None:
    original = call(TENANT_A)
    async with tenant_transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        await repository.create(original)
        role = (
            await session.execute(
                text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
            )
        ).one()
        owner = await session.scalar(
            text("SELECT tableowner = current_user FROM pg_tables WHERE tablename = 'voice_call_sessions'")
        )
        assert role == (False, False)
        assert owner is False
        with pytest.raises(DBAPIError, match="permission denied"):
            await session.execute(
                text("UPDATE voice_call_events SET event_type = 'pipeline.failed' WHERE call_id = :id"),
                {"id": original.call_id},
            )


@pytest.mark.asyncio
async def test_inactive_membership_is_denied() -> None:
    engine = create_async_engine(os.environ["DATABASE_URL"])
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory.begin() as session:
            with pytest.raises(TenantAccessDeniedError):
                await set_tenant_context(
                    session,
                    tenant_id=TENANT_A,
                    identity=AuthenticatedIdentity("inactive", USER_INACTIVE),
                )
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_transaction_local_context_does_not_leak_from_pool() -> None:
    engine = create_async_engine(os.environ["DATABASE_URL"], pool_size=1, max_overflow=0)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("SELECT set_config('app.tenant_id', :tenant, true)"),
                {"tenant": str(TENANT_A)},
            )
        async with engine.begin() as reused:
            assert await reused.scalar(text("SELECT count(*) FROM voice_call_sessions")) == 0
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_optimistic_concurrency_detects_stale_update() -> None:
    original = call(TENANT_A)
    async with tenant_transaction(TENANT_A, USER_A) as session:
        stored = await PostgresVoiceRepository(session).create(original)
    async with tenant_transaction(TENANT_A, USER_A) as first:
        first_result = await PostgresVoiceRepository(first).transition(
            original.call_id, CallState.RINGING, expected_version=stored.version
        )
        assert first_result.call.version == 2
    async with tenant_transaction(TENANT_A, USER_A) as stale:
        with pytest.raises(ConcurrentCallUpdateError):
            await PostgresVoiceRepository(stale).transition(
                original.call_id, CallState.ACTIVE, expected_version=stored.version
            )


@pytest.mark.asyncio
async def test_duplicate_source_event_is_idempotent() -> None:
    original = call(TENANT_A)
    async with tenant_transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        stored = await repository.create(original)
        first = await repository.transition(
            original.call_id,
            CallState.RINGING,
            expected_version=stored.version,
            event_type=CallEventType.PROVIDER_CALLBACK,
            source_event_id="provider-event-1",
            metadata={"transport": "mock"},
        )
        duplicate = await repository.transition(
            original.call_id,
            CallState.RINGING,
            expected_version=stored.version,
            event_type=CallEventType.PROVIDER_CALLBACK,
            source_event_id="provider-event-1",
            metadata={"transport": "mock"},
        )
        assert first.call.version == 2
        assert duplicate.duplicate_source_event is True
        assert duplicate.call.version == 2


@pytest.mark.asyncio
async def test_lifecycle_and_event_rollback_atomically() -> None:
    original = call(TENANT_A)
    async with tenant_transaction(TENANT_A, USER_A) as session:
        await PostgresVoiceRepository(session).create(original)
    with pytest.raises(RuntimeError, match="force rollback"):
        async with tenant_transaction(TENANT_A, USER_A) as session:
            repository = PostgresVoiceRepository(session)
            await repository.transition(original.call_id, CallState.RINGING, expected_version=1)
            raise RuntimeError("force rollback")
    async with tenant_transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        assert (await repository.require(original.call_id)).session.state is CallState.CREATED
        assert len(await repository.history(original.call_id)) == 1
