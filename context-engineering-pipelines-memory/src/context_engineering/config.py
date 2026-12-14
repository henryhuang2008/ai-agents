"""Offline configuration validation; no client or database is constructed here."""

from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
import re

from pydantic import Field, PositiveFloat, PositiveInt, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="forbid",
        hide_input_in_errors=True, validate_default=True,
    )

    deepseek_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    database_url: SecretStr | None = Field(default=None, exclude=True, repr=False)
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    deepseek_thinking: Literal["disabled", "enabled"] = "disabled"
    deepseek_max_output_tokens: PositiveInt = 2048
    request_timeout_seconds: PositiveFloat = 30
    max_request_retries: Annotated[int, Field(ge=0, le=5)] = 2
    max_tool_rounds: Annotated[int, Field(ge=2, le=10)] = 4
    max_tool_calls_per_round: Annotated[int, Field(ge=1, le=5)] = 3
    max_structured_repairs: Annotated[int, Field(ge=0, le=2)] = 1

    context_window_tokens: PositiveInt = 32768
    context_input_tokens: PositiveInt = 12000
    context_reserve_tokens: PositiveInt = 1024
    summary_trigger_tokens: PositiveInt = 8000
    recent_message_limit: PositiveInt = 12
    memory_result_limit: Annotated[int, Field(ge=1, le=20)] = 5

    prompt_dir: Path = Path("prompts")
    artifact_dir: Path = Path("data/artifacts")
    prompt_release_dir: Path = Path("data/prompt_releases")
    migration_dir: Path = Path("migrations")
    artifact_excerpt_bytes: Annotated[int, Field(ge=256, le=16384)] = 4096
    prompt_release_id: str | None = None
    prompt_manifest_dir: Path = Path("prompts/releases")
    trace_content_enabled: bool = True
    summary_max_bytes: Annotated[int, Field(ge=512, le=8192)] = 2048

    history_retention_days: PositiveInt | None = 90
    task_retention_days: PositiveInt | None = 30
    checkpoint_retention_days: PositiveInt | None = 30
    memory_retention_days: PositiveInt | None = 365
    artifact_retention_days: PositiveInt | None = 30
    trace_retention_days: PositiveInt | None = 14

    @field_validator("deepseek_api_key", "database_url", mode="before")
    @classmethod
    def empty_secret_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("deepseek_base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment):
            raise ValueError("DeepSeek base URL must be HTTPS without credentials, query, or fragment")
        return value.rstrip("/")

    @field_validator("deepseek_model")
    @classmethod
    def validate_model(cls, value: str) -> str:
        if not value.strip() or any(char.isspace() for char in value):
            raise ValueError("model identifier must be non-empty and contain no whitespace")
        return value

    @field_validator("prompt_release_id", mode="before")
    @classmethod
    def validate_release_id(cls, value):
        if value is None or value == "":
            return None
        if not isinstance(value, str) or not re.fullmatch(r"r_[a-f0-9]{24}", value):
            raise ValueError("prompt release ID must be a published r_ identifier")
        return value

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None:
            parsed = urlsplit(value.get_secret_value())
            if (parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname
                    or parsed.path in {"", "/"}):
                raise ValueError("database URL must identify a PostgreSQL host and database")
        return value

    @model_validator(mode="after")
    def validate_token_budgets(self) -> "Settings":
        used = self.context_input_tokens + self.deepseek_max_output_tokens + self.context_reserve_tokens
        if used > self.context_window_tokens:
            raise ValueError("input, output, and reserve budgets exceed the application context window")
        if self.summary_trigger_tokens > self.context_input_tokens:
            raise ValueError("summary trigger must not exceed the input budget")
        return self

    def require_runtime_settings(self, *, database: bool = True) -> None:
        """Check readiness without connecting; Stage 1 itself does not need secrets."""
        missing = []
        if self.deepseek_api_key is None:
            missing.append("DEEPSEEK_API_KEY")
        if database and self.database_url is None:
            missing.append("DATABASE_URL")
        if missing:
            raise ValueError("Missing runtime settings: " + ", ".join(missing))
