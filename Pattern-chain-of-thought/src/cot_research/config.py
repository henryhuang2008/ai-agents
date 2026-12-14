"""Explicit configuration with credential-safe diagnostics."""

import os
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

from cot_research.storage import read_json


class ConfigurationError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    provider: str
    model: str
    base_url: str
    api_key: str = field(repr=False)
    paid_enabled: bool = False
    budget: Decimal = Decimal(0)
    thinking: str = "disabled"

    def public(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model,
            "key_configured": bool(self.api_key),
            "paid_enabled": self.paid_enabled,
            "budget_usd": str(self.budget),
            "thinking": self.thinking,
        }


def load_settings(root: Path, require_key: bool = False) -> Settings:
    load_dotenv(root / ".env", override=False)
    provider = os.getenv("LLM_PROVIDER", "deepseek").strip().lower()
    if provider not in {"deepseek", "openai"}:
        raise ConfigurationError("LLM_PROVIDER must be deepseek or openai.")
    prefix = provider.upper()
    defaults = {
        "deepseek": ("https://api.deepseek.com", "deepseek-flash"),
        "openai": ("https://api.openai.com/v1", ""),
    }
    base = os.getenv(f"{prefix}_BASE_URL", defaults[provider][0]).strip().rstrip("/")
    model = os.getenv(f"{prefix}_MODEL", defaults[provider][1]).strip()
    key = os.getenv(f"{prefix}_API_KEY", "").strip()
    parsed = urlparse(base)
    if (
        parsed.scheme != "https"
        or parsed.hostname != urlparse(defaults[provider][0]).hostname
    ):
        raise ConfigurationError(
            "Only the selected provider's official HTTPS endpoint is supported."
        )
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ConfigurationError(
            "API base URL must not contain credentials, query parameters, or fragments."
        )
    if not model or len(model) > 100 or any(c.isspace() for c in model):
        raise ConfigurationError(f"Set a valid {prefix}_MODEL.")
    if require_key and not key:
        raise ConfigurationError(f"Set {prefix}_API_KEY locally.")
    enabled = os.getenv("LLM_PAID_CALLS_ENABLED", "false").strip().lower()
    if enabled not in {"true", "false"}:
        raise ConfigurationError("LLM_PAID_CALLS_ENABLED must be true or false.")
    try:
        budget = Decimal(os.getenv("LLM_BUDGET_USD", "0"))
        if not budget.is_finite() or budget < 0:
            raise InvalidOperation
    except InvalidOperation:
        raise ConfigurationError(
            "LLM_BUDGET_USD must be a finite nonnegative decimal."
        ) from None
    thinking = (
        os.getenv("DEEPSEEK_THINKING", "disabled")
        if provider == "deepseek"
        else "disabled"
    )
    if thinking != "disabled":
        raise ConfigurationError(
            "The configured workflow requires native thinking disabled."
        )
    return Settings(provider, model, base, key, enabled == "true", budget, thinking)


def experiment_config_path(root: Path) -> Path:
    load_dotenv(root / ".env", override=False)
    default = (
        "config/deepseek-staged.json"
        if os.getenv("LLM_PROVIDER", "deepseek").strip().lower() == "deepseek"
        else "config/experiment.json"
    )
    candidate = (root / os.getenv("EXPERIMENT_CONFIG", default)).resolve()
    if not candidate.is_relative_to(root.resolve()):
        raise ConfigurationError(
            "EXPERIMENT_CONFIG must point inside the project root."
        )
    return candidate


def experiment_config(root: Path) -> dict:
    config = read_json(experiment_config_path(root))
    if config.get("workflow", "baseline") not in {"baseline", "staged"}:
        raise ConfigurationError("Experiment workflow must be baseline or staged.")
    if (
        config.get("workflow") == "staged"
        and not 1 <= config.get("max_calculations", 40) <= 40
    ):
        raise ConfigurationError("Staged calculation limit must be between 1 and 40.")
    experiment_id = config.get("experiment_id", "")
    if not experiment_id or any(not (c.isalnum() or c in "-_") for c in experiment_id):
        raise ConfigurationError(
            "Experiment ID must contain only letters, numbers, hyphens, and underscores."
        )
    if (
        config["max_tool_rounds"] < 0
        or config["max_output_tokens"] < 1
        or config["max_attempts"] < 1
    ):
        raise ConfigurationError("Invalid experiment request limits.")
    return config
