import os
from itertools import count
from contextlib import asynccontextmanager
from dataclasses import replace
from uuid import UUID, uuid4

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.security import AuthenticatedIdentity, TenantAccessDeniedError, set_tenant_context
from voice_service.postgres import PostgresVoiceRepository
from voice_service.providers.brilliant.adapter import BrilliantAdapter
from voice_service.providers.brilliant.config import BrilliantConfig
from voice_service.providers.brilliant.models import AdapterOutcome, BrilliantEventType
from voice_service.providers.brilliant.security import (
    ProviderAccountMapping,
    ProviderAccountRegistry,
    SimulatorEventAuthority,
    SpoofedTenantError,
    UnknownProviderAccount,
    UntrustedProviderEvent,
)
from voice_service.providers.brilliant.simulator import BrilliantSimulator


TENANT_A = UUID("61000000-0000-0000-0000-000000000001")
TENANT_B = UUID("62000000-0000-0000-0000-000000000002")
USER_A = UUID("63000000-0000-0000-0000-000000000003")
USER_B = UUID("64000000-0000-0000-0000-000000000004")
USER_INACTIVE = UUID("65000000-0000-0000-0000-000000000005")
ACCOUNT_A = "sim-brilliant-account-a"
ACCOUNT_B = "sim-brilliant-account-b"
SIMULATION_SEQUENCE = count(1)
TEST_RUN_NAMESPACE = uuid4().hex[:8]


@pytest.fixture(scope="module", autouse=True)
async def seed_brilliant_tenants() -> None:
    connection = await asyncpg.connect(os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", ""))
    try:
        await connection.execute(
            """
            INSERT INTO tenants (id, slug, name, status) VALUES
              ($1, 'brilliant-tenant-a', 'Brilliant Tenant A', 'active'),
              ($2, 'brilliant-tenant-b', 'Brilliant Tenant B', 'active')
            ON CONFLICT (id) DO NOTHING
            """,
            TENANT_A, TENANT_B,
        )
        await connection.execute(
            """
            INSERT INTO users (id, external_subject, status) VALUES
              ($1, 'brilliant-user-a', 'active'),
              ($2, 'brilliant-user-b', 'active'),
              ($3, 'brilliant-user-inactive', 'active')
            ON CONFLICT (id) DO NOTHING
            """,
            USER_A, USER_B, USER_INACTIVE,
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
async def transaction(tenant_id: UUID, user_id: UUID):
    engine = create_async_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory.begin() as session:
            await set_tenant_context(
                session,
                tenant_id=tenant_id,
                identity=AuthenticatedIdentity(f"brilliant:{user_id}", user_id),
            )
            yield session
    finally:
        await engine.dispose()


def integration(tenant_id: UUID = TENANT_A, account_id: str = ACCOUNT_A):
    authority = SimulatorEventAuthority()
    simulator = BrilliantSimulator(
        authority,
        account_id=account_id,
        call_namespace=f"sim-it-{TEST_RUN_NAMESPACE}-{next(SIMULATION_SEQUENCE):04d}",
    )
    adapter = BrilliantAdapter(
        config=BrilliantConfig(),
        accounts=ProviderAccountRegistry(
            [
                ProviderAccountMapping(ACCOUNT_A, TENANT_A),
                ProviderAccountMapping(ACCOUNT_B, TENANT_B),
            ]
        ),
        authority=authority,
    )
    return authority, simulator, adapter, tenant_id


async def apply_events(adapter, authority, repository, tenant_id, events):
    return [
        await adapter.process_simulator_event(
            event,
            trusted_tenant_id=tenant_id,
            proof=authority.proof,
            repository=repository,
        )
        for event in events
    ]


@pytest.mark.asyncio
async def test_simulated_incoming_call_persists_and_survives_restart() -> None:
    authority, simulator, adapter, tenant_id = integration()
    async with transaction(TENANT_A, USER_A) as session:
        results = await apply_events(
            adapter, authority, PostgresVoiceRepository(session), tenant_id, simulator.incoming_completed()
        )
        assert [result.status for result in results] == ["created", "ringing", "active", "completed"]
        call_id = results[-1].call_id
    async with transaction(TENANT_A, USER_A) as restarted:
        repository = PostgresVoiceRepository(restarted)
        assert (await repository.require(call_id)).session.state.value == "completed"
        assert len(await repository.history(call_id)) == 4


@pytest.mark.asyncio
async def test_duplicate_provider_event_is_idempotent() -> None:
    authority, simulator, adapter, tenant_id = integration()
    events = BrilliantSimulator.duplicate(simulator.incoming_completed())
    async with transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        results = await apply_events(adapter, authority, repository, tenant_id, events)
        assert results[-1].outcome is AdapterOutcome.DUPLICATE
        assert len(await repository.history(results[-1].call_id)) == 4


@pytest.mark.asyncio
async def test_out_of_order_events_are_not_forced() -> None:
    authority, simulator, adapter, tenant_id = integration()
    events = BrilliantSimulator.out_of_order(simulator.incoming_completed())
    async with transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        results = await apply_events(adapter, authority, repository, tenant_id, events)
        assert results[1].outcome is AdapterOutcome.OUT_OF_ORDER
        assert results[-1].outcome is AdapterOutcome.OUT_OF_ORDER
        assert (await repository.require(results[-1].call_id)).session.state.value == "ringing"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        ("outgoing_completed", "completed"),
        ("missed", "cancelled"),
        ("busy", "cancelled"),
        ("rejected", "cancelled"),
        ("failed", "failed"),
        ("transferred", "transferred"),
    ],
)
async def test_simulated_terminal_scenarios_persist(scenario: str, expected: str) -> None:
    authority, simulator, adapter, tenant_id = integration()
    async with transaction(TENANT_A, USER_A) as session:
        results = await apply_events(
            adapter,
            authority,
            PostgresVoiceRepository(session),
            tenant_id,
            getattr(simulator, scenario)(),
        )
        assert results[-1].status == expected


@pytest.mark.asyncio
async def test_unknown_account_spoofed_tenant_and_untrusted_event_are_rejected() -> None:
    authority, simulator, adapter, _ = integration()
    event = simulator.incoming_completed()[0]
    async with transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        with pytest.raises(UnknownProviderAccount):
            await adapter.process_simulator_event(
                replace(event, account_id="unknown-account"),
                trusted_tenant_id=TENANT_A,
                proof=authority.proof,
                repository=repository,
            )
        with pytest.raises(SpoofedTenantError):
            await adapter.process_simulator_event(
                replace(event, claimed_tenant_id=TENANT_B),
                trusted_tenant_id=TENANT_A,
                proof=authority.proof,
                repository=repository,
            )
        with pytest.raises(UntrustedProviderEvent):
            await adapter.process_simulator_event(
                event,
                trusted_tenant_id=TENANT_A,
                proof=object(),
                repository=repository,
            )


@pytest.mark.asyncio
async def test_cross_tenant_account_and_call_access_are_denied() -> None:
    authority_b, simulator_b, adapter_b, _ = integration(TENANT_B, ACCOUNT_B)
    async with transaction(TENANT_B, USER_B) as session:
        results = await apply_events(
            adapter_b,
            authority_b,
            PostgresVoiceRepository(session),
            TENANT_B,
            simulator_b.incoming_completed(),
        )
        call_id = results[-1].call_id
    authority_a, simulator_a, adapter_a, _ = integration()
    async with transaction(TENANT_A, USER_A) as session:
        repository = PostgresVoiceRepository(session)
        assert await repository.get(call_id) is None
        with pytest.raises(SpoofedTenantError):
            await adapter_a.process_simulator_event(
                simulator_a.incoming_completed()[0],
                trusted_tenant_id=TENANT_B,
                proof=authority_a.proof,
                repository=repository,
            )


@pytest.mark.asyncio
async def test_inactive_member_cannot_process_provider_events() -> None:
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
async def test_adapter_transaction_rolls_back_as_a_unit() -> None:
    authority, simulator, adapter, tenant_id = integration()
    provider_call_id = simulator.incoming_completed()[0].provider_call_id
    with pytest.raises(RuntimeError, match="rollback"):
        async with transaction(TENANT_A, USER_A) as session:
            repository = PostgresVoiceRepository(session)
            event = simulator.incoming_completed()[0]
            provider_call_id = event.provider_call_id
            await adapter.process_simulator_event(
                event,
                trusted_tenant_id=tenant_id,
                proof=authority.proof,
                repository=repository,
            )
            raise RuntimeError("rollback")
    async with transaction(TENANT_A, USER_A) as session:
        assert await PostgresVoiceRepository(session).find_by_provider_call_id(
            "brilliant", provider_call_id
        ) is None
