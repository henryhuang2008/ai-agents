"""Runner settings and paths relative to the project checkout."""

import json
import os
from collections.abc import Mapping
from pathlib import Path

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, JsonValue, SecretStr

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MCP_SSE_URL = "http://127.0.0.1:8000/sse"


class ConfigurationError(ValueError):
    """An actionable configuration problem, without credential values."""


class RunnerSettings(BaseModel):
    model_config = ConfigDict(frozen=True, validate_default=True)

    llm_provider: str | None = None
    llm_model: str | None = None
    llm_api_key: SecretStr | None = Field(default=None, repr=False, exclude=True)
    llm_base_url: AnyHttpUrl | None = None
    llm_options: dict[str, JsonValue] = Field(default_factory=dict, repr=False, exclude=True)
    mcp_sse_url: AnyHttpUrl = DEFAULT_MCP_SSE_URL

    def require_llm(self) -> None:
        """Validate the settings needed to run the agent or a model diagnostic."""
        if not self.llm_provider or not self.llm_provider.strip() or self.llm_provider.strip().lower() == "none":
            raise ConfigurationError("Set LLM_PROVIDER to select a chat model provider.")
        if not self.llm_model or not self.llm_model.strip():
            raise ConfigurationError("Set LLM_MODEL to select a chat model.")
        reserved = {"model", "model_provider", "api_key", "base_url", "configurable_fields", "config_prefix"}
        if reserved.intersection(self.llm_options):
            raise ConfigurationError("LLM_OPTIONS cannot override model, provider, credentials, endpoint or configurable fields.")


def load_settings(
    env: Mapping[str, str] | None = None, *, mcp_url: str | None = None
) -> RunnerSettings:
    """An explicit endpoint takes precedence over MCP_SSE_URL."""
    values = os.environ if env is None else env

    def optional(name: str) -> str | None:
        value = values.get(name, "").strip()
        return value or None

    api_key = optional("LLM_API_KEY")
    try:
        options = json.loads(optional("LLM_OPTIONS") or "{}")
    except ValueError:
        raise ConfigurationError("LLM_OPTIONS must be a JSON object.") from None
    if not isinstance(options, dict):
        raise ConfigurationError("LLM_OPTIONS must be a JSON object.")
    return RunnerSettings(
        llm_provider=optional("LLM_PROVIDER"),
        llm_model=optional("LLM_MODEL"),
        llm_api_key=SecretStr(api_key) if api_key else None,
        llm_base_url=optional("LLM_BASE_URL"),
        llm_options=options,
        mcp_sse_url=mcp_url if mcp_url is not None else optional("MCP_SSE_URL") or DEFAULT_MCP_SSE_URL,
    )
