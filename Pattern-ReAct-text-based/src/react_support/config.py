"""Explicit settings loading and validation for the selected services.

Importing this module does not read .env or initialize a provider client.
"""

from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ChatProvider = Literal["deepseek", "openai"]


class ConfigurationError(ValueError):
    """A configuration error whose message never contains credential values."""


class Settings(BaseSettings):
    """Parse settings without requiring credentials for unused services."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        hide_input_in_errors=True,
        validate_default=True,
    )

    project_root: Path = Field(default=PROJECT_ROOT, exclude=True, repr=False)
    llm_provider: ChatProvider = "deepseek"
    deepseek_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    deepseek_model: str | None = "deepseek-flash"
    deepseek_base_url: str | None = "https://api.deepseek.com"
    openai_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    openai_model: str | None = None
    openai_base_url: str | None = None
    llm_timeout_seconds: float = Field(default=60, gt=0, allow_inf_nan=False)
    llm_max_retries: int = Field(default=2, ge=0)

    policy_source_dir: Path = Path("data/policies")
    policy_chunk_size: int = Field(default=600, ge=8, le=2000)
    policy_chunk_overlap: int = Field(default=100, ge=0)
    policy_candidate_count: int = Field(default=8, ge=1, le=100)
    policy_max_excerpts: int = Field(default=4, ge=1, le=20)
    policy_max_evidence_chars: int = Field(default=16000, ge=1)
    state_db_path: Path = Path(".local/state.sqlite3")
    proposal_ttl_seconds: int = Field(default=900, gt=0)
    business_timezone: str = "Asia/Shanghai"
    max_agent_steps: int = Field(default=8, gt=0)
    agent_max_repairs: int = Field(default=3, ge=0)
    agent_max_identical_actions: int = Field(default=2, ge=1)
    agent_max_message_chars: int = Field(default=4000, ge=1)
    agent_max_model_output_chars: int = Field(default=16000, ge=1)
    agent_max_observation_chars: int = Field(default=24000, ge=256)
    agent_max_history_chars: int = Field(default=64000, ge=1024)
    agent_model_timeout_seconds: float = Field(default=180, gt=0, allow_inf_nan=False)
    agent_tool_timeout_seconds: float = Field(default=180, gt=0, allow_inf_nan=False)
    agent_turn_timeout_seconds: float = Field(default=300, gt=0, allow_inf_nan=False)
    trace_enabled: bool = False

    @field_validator(
        "deepseek_api_key",
        "deepseek_model",
        "deepseek_base_url",
        "openai_api_key",
        "openai_model",
        "openai_base_url",
        mode="before",
    )
    @classmethod
    def normalize_optional(cls, value: object) -> object:
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("business_timezone", mode="before")
    @classmethod
    def require_nonempty_string(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("This setting must not be blank.")
        return value

    @field_validator("business_timezone")
    @classmethod
    def require_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("BUSINESS_TIMEZONE must be a recognized IANA timezone.") from exc
        return value

    @model_validator(mode="after")
    def resolve_paths(self) -> "Settings":
        if self.policy_chunk_overlap >= self.policy_chunk_size:
            raise ValueError("POLICY_CHUNK_OVERLAP must be smaller than POLICY_CHUNK_SIZE.")
        self.project_root = self.project_root.resolve()
        for name in ("policy_source_dir", "state_db_path"):
            path = getattr(self, name)
            if not path.is_absolute():
                path = self.project_root / path
            setattr(self, name, path.resolve())
        return self

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.business_timezone)

    def validate_for_chat(self) -> None:
        """Require settings for the selected chat provider, without contacting it."""
        if self.llm_provider == "deepseek":
            self._require("DEEPSEEK_API_KEY", self.deepseek_api_key)
            self._require("DEEPSEEK_MODEL", self.deepseek_model)
            self._require("DEEPSEEK_BASE_URL", self.deepseek_base_url)
            self._validate_api_url("DEEPSEEK_BASE_URL", self.deepseek_base_url)
        else:
            self._require("OPENAI_API_KEY", self.openai_api_key)
            self._require("OPENAI_MODEL", self.openai_model)
            if self.openai_base_url is not None:
                self._validate_api_url("OPENAI_BASE_URL", self.openai_base_url)

    @property
    def chat_model(self) -> str | None:
        """The configured model for the selected chat provider only."""
        return {
            "deepseek": self.deepseek_model,
            "openai": self.openai_model,
        }[self.llm_provider]

    @staticmethod
    def _require(name: str, value: object) -> None:
        if value is None:
            raise ConfigurationError(f"Set {name} before using the selected service.")

    @staticmethod
    def _validate_api_url(name: str, value: str | None) -> None:
        try:
            parts = urlsplit(value or "")
            # Accessing port also rejects malformed/non-numeric port values.
            _ = parts.port
            valid = (
                parts.scheme in {"http", "https"}
                and bool(parts.hostname)
                and parts.username is None
                and parts.password is None
                and not parts.query
                and not parts.fragment
                and not any(character.isspace() for character in (value or ""))
            )
        except ValueError:
            valid = False
        if not valid:
            raise ConfigurationError(
                f"{name} must be an HTTP(S) API base URL without credentials, query, or fragment."
            )


def load_settings(project_root: Path = PROJECT_ROOT) -> Settings:
    """Load this project's .env regardless of the IDE working directory.

    Explicit settings arguments override process environment, which overrides .env.
    This function only parses settings; callers validate the service they will use.
    """
    root = project_root.resolve()
    return Settings(project_root=root, _env_file=root / ".env")
