from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_secret_key: SecretStr
    database_url: SecretStr
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    frontend_origin: str = "http://localhost:5173"
    cookie_secure: bool = False
    session_hours: int = Field(default=12, ge=1, le=168)
    demo_email: str = "demo@example.com"
    demo_password: SecretStr = SecretStr("local-demo-only")
    llm_provider: str = "deepseek"
    llm_model: str = "deepseek/deepseek-chat"
    llm_timeout_seconds: int = Field(default=60, ge=1, le=120)
    llm_max_retries: int = Field(default=2, ge=0, le=3)
    deepseek_api_key: SecretStr = SecretStr("")
    deepseek_base_url: str = "https://api.deepseek.com"
    openai_api_key: SecretStr = SecretStr("")
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr = SecretStr("")
    langsmith_project: str = "incident-assistant"
    langsmith_workspace_id: str = ""
    langsmith_endpoint: str = "https://api.smith.langchain.com"
    agent_max_steps: int = Field(default=12, ge=2, le=20)
    agent_max_tool_calls: int = Field(default=20, ge=4, le=30)
    agent_run_timeout_seconds: int = Field(default=300, ge=30, le=600)
    max_request_bytes: int = Field(default=65536, ge=8192, le=262144)
    login_requests_per_minute: int = Field(default=30, ge=1, le=300)
    investigations_per_minute: int = Field(default=10, ge=1, le=100)
    max_active_investigations: int = Field(default=3, ge=1, le=10)

    @field_validator("deepseek_base_url")
    @classmethod
    def validate_remote_endpoint(cls, value: str) -> str:
        parsed = urlparse(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Remote endpoints require HTTPS without credentials, query, or fragment"
            )
        return value.rstrip("/")

    @field_validator("app_secret_key")
    @classmethod
    def validate_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("APP_SECRET_KEY must contain at least 32 characters")
        return value

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(("postgresql+psycopg://", "sqlite+pysqlite://")):
            raise ValueError(
                "DATABASE_URL must use postgresql+psycopg (or sqlite+pysqlite for tests)"
            )
        return value

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, value: SecretStr) -> SecretStr:
        if urlparse(value.get_secret_value()).scheme not in {"redis", "rediss"}:
            raise ValueError("REDIS_URL must use redis or rediss")
        return value

    @field_validator("frontend_origin")
    @classmethod
    def validate_origin(cls, value: str) -> str:
        parsed = urlparse(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
        ):
            raise ValueError("FRONTEND_ORIGIN must be an HTTP(S) origin without a path")
        return value.rstrip("/")

    @model_validator(mode="after")
    def production_requirements(self) -> "Settings":
        if self.app_env == "production":
            if not self.database_url.get_secret_value().startswith("postgresql+psycopg://"):
                raise ValueError("Production requires PostgreSQL")
            if not self.cookie_secure or not self.frontend_origin.startswith("https://"):
                raise ValueError("Production requires secure cookies and an HTTPS frontend origin")
            if "replace-with" in self.app_secret_key.get_secret_value():
                raise ValueError("Replace the example application secret before production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
