from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    deepseek_api_key: SecretStr | None = None
    model_alias: str = Field(default="deepseek-chat", min_length=1)
    request_timeout: float = Field(default=30.0, gt=0, le=300)
    max_retries: int = Field(default=2, ge=0, le=5)
    max_model_calls_per_case: int = Field(default=24, gt=0, le=100)
    max_supervisor_iterations: int = Field(default=8, gt=0, le=30)
    max_specialist_iterations: int = Field(default=6, gt=0, le=20)
    case_timeout_seconds: float = Field(default=180, gt=0, le=600)
