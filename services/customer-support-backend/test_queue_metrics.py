import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.services.analytics import AnalyticsService


async def main() -> None:
    engine = create_async_engine(
        "postgresql+asyncpg://supportops:supportops@localhost:5432/supportops"
    )
    async_session = async_sessionmaker(engine, expire_on_commit=False)
    async with async_session() as session:
        metrics = await AnalyticsService(session).queue_metrics()
        print(metrics)


if __name__ == "__main__":
    asyncio.run(main())
