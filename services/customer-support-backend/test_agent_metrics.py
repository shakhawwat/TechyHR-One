import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.services.analytics import AnalyticsService


async def main() -> None:
    engine = create_async_engine(
        "postgresql+asyncpg://postgres:postgres@localhost:5432/supportops"
    )
    async_session = async_sessionmaker(engine, expire_on_commit=False)
    async with async_session() as session:
        metrics = await AnalyticsService(session).agent_metrics()
        print(metrics["agents"][0].keys() if metrics["agents"] else "Empty")


if __name__ == "__main__":
    asyncio.run(main())
