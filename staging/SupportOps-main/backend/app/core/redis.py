from redis.asyncio import Redis

from app.core.config import settings


redis_client = Redis.from_url(
    settings.redis_url,
    encoding="utf-8",
    decode_responses=True,
)


async def check_redis_connection() -> bool:
    try:
        response = await redis_client.ping()
        return bool(response)
    except Exception:
        return False


async def close_redis_connection() -> None:
    try:
        await redis_client.aclose()
    except RuntimeError as exc:
        if "Event loop is closed" not in str(exc):
            raise
