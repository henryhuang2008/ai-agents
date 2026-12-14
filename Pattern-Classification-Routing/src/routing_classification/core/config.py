"""Provider-neutral environment configuration; loading settings makes no model calls."""

from pathlib import Path
from typing import Any, Self

from pydantic import AliasChoices, AnyHttpUrl, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        extra="ignore",
        hide_input_in_errors=True,
        populate_by_name=True,
    )

    # Legacy environment names remain aliases so existing setups continue to work.
    llm_api_key: SecretStr | None = Field(
        default=None,
        repr=False,
        exclude=True,
        validation_alias=AliasChoices("LLM_API_KEY", "DEEPSEEK_API_KEY"),
    )
    llm_model: str = Field(
        default="deepseek-chat",
        min_length=1,
        validation_alias=AliasChoices("LLM_MODEL", "DEEPSEEK_MODEL"),
    )
    llm_base_url: AnyHttpUrl = Field(
        default=AnyHttpUrl("https://api.deepseek.com"),
        validation_alias=AliasChoices("LLM_BASE_URL", "DEEPSEEK_BASE_URL"),
    )
    llm_timeout_seconds: float = Field(
        default=30,
        gt=0,
        allow_inf_nan=False,
        validation_alias=AliasChoices("LLM_TIMEOUT_SECONDS", "DEEPSEEK_TIMEOUT_SECONDS"),
    )
    max_tasks: int = Field(default=5, strict=True, ge=1, le=10)
    max_agent_turns: int = Field(default=3, strict=True, ge=2, le=5)
    max_input_chars: int = Field(default=10000, strict=True, ge=1)
    max_answer_chars: int = Field(default=20000, strict=True, ge=1)

    def __init__(self, *, env_file: Path | None = PROJECT_ROOT / ".env", **values: Any) -> None:
        super().__init__(_env_file=env_file, **values)

    @model_validator(mode="after")
    def validate_endpoint(self) -> Self:
        url = self.llm_base_url
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("LLM URL must not contain credentials, queries, or fragments.")
        return self


def load_settings() -> Settings:
    return Settings()
