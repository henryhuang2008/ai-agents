from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


Environment = Literal["development", "test", "production"]

PROJECT_BY_ENVIRONMENT: dict[Environment, str] = {
    "development": "support-development",
    "test": "support-test",
    "production": "support-production",
}


class ConfigurationError(ValueError):
    """Raised when application configuration is unsafe or incomplete."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Environment = "development"

    deepseek_api_key: SecretStr | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str | None = None

    dashscope_api_key: SecretStr | None = None
    bailian_base_url: str | None = None
    bailian_embedding_model: str | None = None
    bailian_embedding_dimensions: int = 256

    langsmith_api_key: SecretStr | None = None
    langsmith_tracing: bool = False
    langsmith_project: str | None = None
    langsmith_endpoint: str | None = None
    app_version: str = "0.1.0"
    prompt_version: str = "prompt-v1"
    provider_timeout_seconds: float = 30.0
    provider_max_retries: int = 2

    @model_validator(mode="after")
    def validate_project_routing(self) -> "Settings":
        configured_project = self.langsmith_project
        expected_project = PROJECT_BY_ENVIRONMENT[self.app_env]

        if configured_project is not None and configured_project != expected_project:
            raise ConfigurationError(
                f"APP_ENV={self.app_env} requires LANGSMITH_PROJECT={expected_project}; "
                "the configured project name was rejected."
            )

        return self

    @property
    def langsmith_project_for_environment(self) -> str:
        return self.langsmith_project or PROJECT_BY_ENVIRONMENT[self.app_env]

    def require_deepseek(self) -> None:
        missing: list[str] = []
        if self.deepseek_api_key is None:
            missing.append("DEEPSEEK_API_KEY")
        if not self.deepseek_model:
            missing.append("DEEPSEEK_MODEL")
        if missing:
            raise ConfigurationError(
                "Missing settings required for DeepSeek generation: " + ", ".join(missing)
            )

    def require_bailian(self) -> None:
        missing: list[str] = []
        if self.dashscope_api_key is None:
            missing.append("DASHSCOPE_API_KEY")
        if not self.bailian_base_url:
            missing.append("BAILIAN_BASE_URL")
        if not self.bailian_embedding_model:
            missing.append("BAILIAN_EMBEDDING_MODEL")
        if missing:
            raise ConfigurationError(
                "Missing settings required for Bailian embedding: " + ", ".join(missing)
            )


def load_settings() -> Settings:
    try:
        return Settings()
    except ValueError as exc:
        message = str(exc)
        for secret_name in (
            "DEEPSEEK_API_KEY",
            "DASHSCOPE_API_KEY",
            "LANGSMITH_API_KEY",
        ):
            message = message.replace(secret_name + "=*", secret_name)
        raise ConfigurationError("Invalid application configuration.") from exc
