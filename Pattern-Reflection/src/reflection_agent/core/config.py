"""Validated settings, loaded explicitly without creating a network client."""

import os
from collections.abc import Mapping
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr


class Settings(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
        allow_inf_nan=False,
    )

    deepseek_model: str = Field(default="deepseek-chat", min_length=1)
    deepseek_api_key: SecretStr | None = Field(default=None, exclude=True)
    deepseek_base_url: HttpUrl | None = None
    timeout_seconds: float = Field(default=30, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)
    max_output_tokens: int = Field(default=2048, ge=1, le=32768)
    max_revisions: int = Field(default=2, ge=0, le=2)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Self:
        """Read known variables only; blank keys/endpoint overrides are optional."""
        source = os.environ if environ is None else environ
        values: dict[str, Any] = {}
        names = {
            "DEEPSEEK_MODEL": "deepseek_model",
            "DEEPSEEK_TIMEOUT_SECONDS": "timeout_seconds",
            "DEEPSEEK_MAX_RETRIES": "max_retries",
            "DEEPSEEK_MAX_OUTPUT_TOKENS": "max_output_tokens",
            "REFLECTION_MAX_REVISIONS": "max_revisions",
        }
        for environment_name, field_name in names.items():
            if environment_name in source:
                values[field_name] = source[environment_name]
        for environment_name, field_name in (
            ("DEEPSEEK_API_KEY", "deepseek_api_key"),
            ("DEEPSEEK_BASE_URL", "deepseek_base_url"),
        ):
            value = source.get(environment_name, "").strip()
            if value:
                values[field_name] = value
        return cls.model_validate(values)

    def model_kwargs(self) -> dict[str, Any]:
        """Prepare ChatDeepSeek arguments only when an LLM path needs them.

        This does not instantiate a client. Keep the key masked as SecretStr.
        The SDK alone owns the bounded transport retry budget.
        """
        key = self.deepseek_api_key
        if key is None or not key.get_secret_value().strip():
            raise ValueError("DEEPSEEK_API_KEY is required for a DeepSeek model call.")
        options: dict[str, Any] = {
            "model": self.deepseek_model,
            "api_key": key,
            "timeout": self.timeout_seconds,
            "max_retries": self.max_retries,
            "max_tokens": self.max_output_tokens,
        }
        if self.deepseek_base_url is not None:
            options["api_base"] = str(self.deepseek_base_url)
        return options
