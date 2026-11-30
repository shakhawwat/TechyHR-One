from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = Field(
        default="postgresql+asyncpg://techyhr_runtime:change-me@127.0.0.1:5432/techyhr"
    )
    migration_database_url: str = Field(
        default="postgresql+asyncpg://techyhr_owner:change-me@127.0.0.1:5432/techyhr"
    )
    oidc_enabled: bool = False
    oidc_issuer: str | None = None
    oidc_internal_base_url: str | None = None
    oidc_client_id: str | None = None
    oidc_audience: str | None = None
    oidc_redirect_uri: str = "http://127.0.0.1:8765/callback"
    oidc_request_timeout_seconds: float = Field(default=5.0, gt=0, le=15)
    oidc_browser_timeout_seconds: float = Field(default=180.0, gt=0, le=600)
    oidc_clock_skew_seconds: int = Field(default=30, ge=0, le=120)
    whatsapp_messaging_enabled: bool = False
    meta_app_id: str | None = None
    meta_app_secret: SecretStr | None = None
    whatsapp_access_token: SecretStr | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_business_account_id: str | None = None
    whatsapp_webhook_verify_token: SecretStr | None = None
    whatsapp_api_version: str = "v23.0"
    whatsapp_request_timeout_seconds: float = Field(default=10.0, gt=0, le=30)
    groq_enabled: bool = False
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-20b"
    groq_model_allowlist: str = "openai/gpt-oss-20b"
    groq_timeout_seconds: float = Field(default=15.0, gt=0, le=60)
    groq_max_output_tokens: int = Field(default=256, ge=32, le=1024)
    groq_max_retries: int = Field(default=1, ge=0, le=2)
    groq_max_concurrency: int = Field(default=2, ge=1, le=8)
    groq_reasoning_effort: Literal["low", "medium", "high"] | None = "low"
    groq_input_cost_per_million: float = Field(default=0, ge=0)
    groq_output_cost_per_million: float = Field(default=0, ge=0)

    @property
    def groq_allowed_models(self) -> frozenset[str]:
        return frozenset(
            model.strip() for model in self.groq_model_allowlist.split(",") if model.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
