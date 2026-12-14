"""Environment configuration and per-role provider/model resolution."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

type ModelRoute = Literal["deepseek", "openai"]
type ModelRole = Literal["planner", "executor", "reviewer", "writer"]
ROLES: tuple[ModelRole, ...] = ("planner", "executor", "reviewer", "writer")


class ConfigurationError(ValueError):
    """A configuration problem whose message contains no input values."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True, frozen=True
    )
    llm_default_route: ModelRoute = "deepseek"
    deepseek_api_key: SecretStr | None = Field(default=None, repr=False)
    openai_api_key: SecretStr | None = Field(default=None, repr=False)
    llm_deepseek_model: str = "deepseek-chat"
    llm_openai_model: str | None = None
    llm_planner_route: ModelRoute | None = None
    llm_executor_route: ModelRoute | None = None
    llm_reviewer_route: ModelRoute | None = None
    llm_writer_route: ModelRoute | None = None
    llm_planner_model: str | None = None
    llm_executor_model: str | None = None
    llm_reviewer_model: str | None = None
    llm_writer_model: str | None = None
    research_source_mode: Literal["fixture", "web"] = "fixture"
    brave_search_api_key: SecretStr | None = Field(default=None, repr=False)
    llm_request_timeout_seconds: float = Field(default=60, gt=0, allow_inf_nan=False)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    agent_max_tasks: int = Field(default=10, gt=0, le=50)
    agent_max_actions_per_task: int = Field(default=12, gt=0, le=50)
    agent_max_tool_calls: int = Field(default=30, gt=0)
    agent_max_model_calls: int = Field(default=50, gt=1)
    agent_max_plan_revisions: int = Field(default=3, ge=0)
    agent_max_runtime_seconds: float = Field(default=300, gt=0, allow_inf_nan=False)
    agent_max_context_chars: int = Field(default=48000, ge=2000)

    @field_validator("*", mode="before")
    @classmethod
    def normalize(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    def resolve(self, role: ModelRole) -> tuple[ModelRoute, str, SecretStr]:
        route: ModelRoute = getattr(self, f"llm_{role}_route") or self.llm_default_route
        model = getattr(self, f"llm_{role}_model") or getattr(self, f"llm_{route}_model")
        key = getattr(self, f"{route}_api_key")
        if not model or not key or not key.get_secret_value().strip():
            raise ValueError(f"{role} requires its selected provider API key and model ID")
        return route, model, key

    @model_validator(mode="after")
    def validate_roles(self):
        for role in ROLES:
            self.resolve(role)
        return self


def load_settings(env_file: str | Path | None = ".env") -> Settings:
    try:
        return Settings(_env_file=env_file)
    except ValidationError as exc:
        fields = sorted(
            {".".join(map(str, error["loc"])) or "provider roles" for error in exc.errors()}
        )
        raise ConfigurationError("Invalid configuration: " + ", ".join(fields)) from None
