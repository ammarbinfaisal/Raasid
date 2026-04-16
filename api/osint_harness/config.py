from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "OSINT_"}

    # Database
    database_url: str = "postgresql+asyncpg://osint:osint@localhost:5432/osint_harness"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Tabductor
    tabductor_url: str = "http://127.0.0.1:8767"

    # Mailboxes
    mailboxes_url: str = "http://127.0.0.1:9458"
    mailboxes_domain: str = "localhost"

    # LLM Providers
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    # Defaults
    default_llm_provider: str = "anthropic"
    default_fast_model: str = "claude-haiku-4-5-20251001"
    default_strong_model: str = "claude-sonnet-4-6-20250116"
    default_vision_model: str = "claude-sonnet-4-6-20250116"


settings = Settings()
