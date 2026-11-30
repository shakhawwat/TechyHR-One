import argparse
import asyncio
import os
from uuid import UUID
from uuid import uuid4

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.security import AuthenticatedIdentity, set_tenant_context
from voice_service.postgres import PostgresVoiceRepository
from voice_service.providers.brilliant.adapter import BrilliantAdapter
from voice_service.providers.brilliant.config import BrilliantConfig
from voice_service.providers.brilliant.security import (
    ProviderAccountMapping,
    ProviderAccountRegistry,
    SimulatorEventAuthority,
)
from voice_service.providers.brilliant.simulator import BrilliantSimulator


async def run(tenant_id: UUID, user_id: UUID) -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL is required")
    authority = SimulatorEventAuthority()
    simulator = BrilliantSimulator(authority, call_namespace=f"sim-demo-{uuid4().hex[:8]}")
    adapter = BrilliantAdapter(
        config=BrilliantConfig(),
        accounts=ProviderAccountRegistry(
            [ProviderAccountMapping(simulator.account_id, tenant_id)]
        ),
        authority=authority,
    )
    engine = create_async_engine(database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    results = []
    try:
        async with factory.begin() as session:
            await set_tenant_context(
                session,
                tenant_id=tenant_id,
                identity=AuthenticatedIdentity(subject=f"demo:{user_id}", user_id=user_id),
            )
            repository = PostgresVoiceRepository(session)
            for event in simulator.incoming_completed():
                results.append(
                    await adapter.process_simulator_event(
                        event,
                        trusted_tenant_id=tenant_id,
                        proof=authority.proof,
                        repository=repository,
                    )
                )
    finally:
        await engine.dispose()
    final = results[-1]
    print(f"simulated_call_id={final.call_id} status={final.status} persisted=true")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one local Brilliant call simulation")
    parser.add_argument("--tenant-id", type=UUID, required=True)
    parser.add_argument("--user-id", type=UUID, required=True)
    arguments = parser.parse_args()
    asyncio.run(run(arguments.tenant_id, arguments.user_id))


if __name__ == "__main__":
    main()
