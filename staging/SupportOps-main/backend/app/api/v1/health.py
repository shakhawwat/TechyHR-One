from typing import Any

from fastapi import APIRouter, Response, status

from app.core.config import settings
from app.core.database import check_database_connection
from app.core.redis import check_redis_connection


router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live")
async def liveness_check() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "supportops-ai-backend",
        "environment": settings.environment,
    }


@router.get("/ready")
async def readiness_check(response: Response) -> dict[str, Any]:
    database_ready = await check_database_connection()
    redis_ready = await check_redis_connection()

    ready = database_ready and redis_ready

    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "ready" if ready else "not_ready",
        "services": {
            "database": "up" if database_ready else "down",
            "redis": "up" if redis_ready else "down",
        },
    }
