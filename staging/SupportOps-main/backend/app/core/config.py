from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    embedding_provider: str = "deterministic"
    embedding_model: str = "deterministic-hash-v1"
    embedding_dimension: int = 384
    knowledge_vector_weight: float = 0.65
    knowledge_lexical_weight: float = 0.35
    knowledge_min_vector_score: float = 0.10
    knowledge_min_hybrid_score: float = 0.08

    local_embedding_model: str = (
        "sentence-transformers/all-MiniLM-L6-v2"
    )
    local_embedding_device: str = "cpu"
    local_embedding_batch_size: int = 32

    llm_provider: str = "groq"
    groq_api_key: str | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_chat_model: str | None = None
    groq_timeout_seconds: float = 120.0
    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "llama3.2"
    ollama_timeout_seconds: float = 120.0
    ollama_keep_alive: str = "10m"
    llm_temperature: float = 0.2
    llm_max_context_chunks: int = 3
    llm_max_knowledge_characters: int = 5000
    llm_draft_enabled: bool = True
    storage_provider: str = "local"
    local_storage_dir: str = "/tmp/supportops_storage"
    object_storage_bucket: str | None = None
    object_storage_region: str | None = None
    object_storage_endpoint_url: str | None = None
    object_storage_access_key_id: str | None = None
    object_storage_secret_access_key: str | None = None
    object_storage_session_token: str | None = None
    object_storage_key_prefix: str = ""
    object_storage_presign_expiry_seconds: int = 300
    app_name: str = "SupportOps AI API"
    app_version: str = "0.1.0"
    app_description: str = "AI-powered customer-support operations platform."
    environment: str = "development"
    debug: bool = True
    auth_diagnostics_enabled: bool = False
    api_v1_prefix: str = "/api/v1"
    notification_default_page_size: int = 50
    notification_max_page_size: int = 100
    customer_portal_claim_ttl_minutes: int = 20
    sla_warning_fraction: float = 0.75
    sla_urgent_warning_fraction: float = 0.50
    conversation_summary_ttl_days: int = 30
    customer_memory_default_ttl_days: int = 90
    customer_memory_preference_ttl_days: int = 365
    recurring_issue_window_days: int = 90
    recent_resolution_window_days: int = 180
    support_context_max_related_tickets: int = 5
    support_context_max_unresolved_tickets: int = 5
    support_context_max_recent_resolutions: int = 3
    support_context_max_memories: int = 10
    support_context_max_summary_characters: int = 4000
    support_context_memory_confidence_threshold: float = 0.70
    analytics_default_window_days: int = 30
    analytics_cache_ttl_seconds: int = 60
    trace_max_events: int = 200
    evaluation_max_cases_per_execution: int = 500
    evaluation_default_page_size: int = 25
    evaluation_max_page_size: int = 100
    cors_allowed_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3100",
        "http://127.0.0.1:3100",
    ]

    postgres_user: str = "supportops"
    postgres_password: str = "supportops_password"
    postgres_db: str = "supportops_db"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30

    firebase_project_id: str | None = None
    firebase_credentials_path: str | None = None
    firebase_check_revoked: bool = True
    staff_invitation_url_base: str = "http://localhost:3000"
    staff_invitation_email_provider: str = "copy_link"
    resend_api_key: str | None = None
    email_from: str | None = None
    email_timeout_seconds: float = 10.0

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:"
            f"{self.postgres_password}@{self.postgres_host}:"
            f"{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        return (
            f"redis://{self.redis_host}:"
            f"{self.redis_port}/{self.redis_db}"
        )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
