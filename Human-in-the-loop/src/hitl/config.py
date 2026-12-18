from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or a local .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    deepseek_api_key: SecretStr | None = Field(default=None, alias="DEEPSEEK_API_KEY")
    deepseek_base_url: str = Field(
        default="https://api.deepseek.com",
        alias="DEEPSEEK_BASE_URL",
    )
    deepseek_model: str = Field(default="deepseek-chat", alias="DEEPSEEK_MODEL")
    database_url: str = Field(
        default="sqlite:///./db/hitl.sqlite3",
        alias="DATABASE_URL",
    )
    deepseek_timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        alias="DEEPSEEK_TIMEOUT_SECONDS",
    )
    deepseek_max_retries: int = Field(default=2, ge=0, alias="DEEPSEEK_MAX_RETRIES")
    deepseek_max_requests: int = Field(default=3, ge=1, alias="DEEPSEEK_MAX_REQUESTS")
    deepseek_max_tool_calls: int = Field(default=1, ge=0, alias="DEEPSEEK_MAX_TOOL_CALLS")
    hitl_reviewer_id: str = Field(default="local-reviewer", min_length=1, alias="HITL_REVIEWER_ID")

    @property
    def has_deepseek_credentials(self) -> bool:
        return self.deepseek_api_key is not None and bool(self.deepseek_api_key.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()

