from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.main import create_application


def test_cors_is_limited_to_configured_frontend_origins() -> None:
    application = create_application()
    middleware = next(
        item
        for item in application.user_middleware
        if item.cls is CORSMiddleware
    )

    assert middleware.kwargs["allow_origins"] == settings.cors_allowed_origins
    assert "http://localhost:3000" in settings.cors_allowed_origins
    assert "http://127.0.0.1:3000" in settings.cors_allowed_origins
    assert "http://localhost:3100" in settings.cors_allowed_origins
    assert "http://127.0.0.1:3100" in settings.cors_allowed_origins
    assert "*" not in settings.cors_allowed_origins
