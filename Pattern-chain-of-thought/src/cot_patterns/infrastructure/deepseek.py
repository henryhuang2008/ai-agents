from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values

from ..models import ModelConfig


class MissingAPIKeyError(RuntimeError):
    """Raised when a live model run has no configured API key."""


def load_model_settings(project_root: Path | None = None) -> tuple[str | None, str]:
    root = project_root or Path.cwd()
    file_values = dotenv_values(root / ".env")
    key = os.environ["DEEPSEEK_API_KEY"] if "DEEPSEEK_API_KEY" in os.environ else file_values.get("DEEPSEEK_API_KEY")
    model = os.environ["DEEPSEEK_MODEL"] if "DEEPSEEK_MODEL" in os.environ else file_values.get("DEEPSEEK_MODEL")
    model = model or "deepseek-chat"
    return key, model


def require_api_key(project_root: Path | None = None) -> ModelConfig:
    key, model = load_model_settings(project_root)
    if not key:
        raise MissingAPIKeyError(
            "DEEPSEEK_API_KEY is missing. Set it in your process environment or add it "
            "to a user-managed project .env file before running a live method."
        )
    return ModelConfig(model=model)


def create_chat_model(project_root: Path | None = None):
    key, model = load_model_settings(project_root)
    if not key:
        raise MissingAPIKeyError(
            "DEEPSEEK_API_KEY is missing. Set it in your process environment or add it "
            "to a user-managed project .env file before running a live method."
        )
    from langchain_deepseek import ChatDeepSeek

    return ChatDeepSeek(model=model, api_key=key, temperature=0, max_tokens=1800)
