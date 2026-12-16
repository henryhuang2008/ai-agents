"""Application configuration loaded from environment variables."""

from dataclasses import dataclass, field
import math
import os
from pathlib import Path
from typing import Mapping

from dotenv import load_dotenv

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


class ConfigurationError(ValueError):
    """Raised when required application configuration is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    deepseek_api_key: str = field(repr=False)
    deepseek_model: str = "deepseek-chat"
    http_connect_timeout_seconds: float = 5.0
    http_read_timeout_seconds: float = 20.0
    http_max_attempts: int = 3
    http_max_retry_wait_seconds: float = 5.0
    deepseek_max_retries: int = 2
    agent_recursion_limit: int = 16
    geocoding_url: str = GEOCODING_URL
    forecast_url: str = FORECAST_URL


def _positive_float(env: Mapping[str, str], name: str, default: float) -> float:
    value = env.get(name)
    try:
        result = default if value is None else float(value)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a positive number.") from exc
    if not math.isfinite(result) or result <= 0:
        raise ConfigurationError(f"{name} must be a positive number.")
    return result


def _positive_int(env: Mapping[str, str], name: str, default: int) -> int:
    value = env.get(name)
    try:
        result = default if value is None else int(value)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a positive integer.") from exc
    if result <= 0:
        raise ConfigurationError(f"{name} must be a positive integer.")
    return result


def load_settings(
    env: Mapping[str, str] | None = None,
    *,
    dotenv_path: str | Path | None = None,
) -> Settings:
    """Load settings, using a local .env file without overriding the environment."""
    if env is None:
        load_dotenv(dotenv_path=dotenv_path, override=False)
        env = os.environ

    api_key = env.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise ConfigurationError(
            "DEEPSEEK_API_KEY is required. Set it in your environment or in a local .env file."
        )

    model = env.get("DEEPSEEK_MODEL", "deepseek-chat").strip()
    if not model:
        raise ConfigurationError("DEEPSEEK_MODEL must not be empty.")

    return Settings(
        deepseek_api_key=api_key,
        deepseek_model=model,
        http_connect_timeout_seconds=_positive_float(
            env, "HTTP_CONNECT_TIMEOUT_SECONDS", 5.0
        ),
        http_read_timeout_seconds=_positive_float(
            env, "HTTP_READ_TIMEOUT_SECONDS", 20.0
        ),
        http_max_attempts=_positive_int(env, "HTTP_MAX_ATTEMPTS", 3),
        http_max_retry_wait_seconds=_positive_float(
            env, "HTTP_MAX_RETRY_WAIT_SECONDS", 5.0
        ),
        deepseek_max_retries=_positive_int(env, "DEEPSEEK_MAX_RETRIES", 2),
        agent_recursion_limit=_positive_int(env, "AGENT_RECURSION_LIMIT", 16),
    )
