from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.messaging import router as messaging_router
from app.api.knowledge import router as knowledge_router
from app.api.ai_reviews import router as ai_reviews_router
from app.api.outbound import router as outbound_router
from app.api.handover_rules import router as handover_rules_router
from app.api.voice import router as voice_router
from app.middleware import WebhookQueryRedactionMiddleware


def create_app() -> FastAPI:
    application = FastAPI(title="TechyHR One API", version="0.1.0")
    application.add_middleware(WebhookQueryRedactionMiddleware)
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(messaging_router, prefix="/api/v1")
    application.include_router(knowledge_router, prefix="/api/v1")
    application.include_router(ai_reviews_router, prefix="/api/v1")
    application.include_router(outbound_router, prefix="/api/v1")
    application.include_router(handover_rules_router, prefix="/api/v1")
    application.include_router(voice_router, prefix="/api/v1")
    return application


app = create_app()
