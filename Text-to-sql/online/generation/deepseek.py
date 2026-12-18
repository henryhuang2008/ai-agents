"""Explicit DeepSeek chat configuration, with no database tools."""

from dataclasses import dataclass, field
import os
from urllib.parse import urlsplit

from llama_index.llms.openai_like import OpenAILike

from settings import OnlineSettings


@dataclass(frozen=True)
class DeepSeekConfig:
    api_key: str = field(repr=False)
    base_url: str
    model: str
    timeout: int = 15
    max_output_tokens: int = 1536

    @classmethod
    def from_settings(cls, settings: OnlineSettings) -> "DeepSeekConfig":
        if not settings.deepseek_api_key.strip():
            raise ValueError("Set DEEPSEEK_API_KEY before SQL generation.")
        endpoint = settings.deepseek_base_url.strip().rstrip("/")
        url = urlsplit(endpoint)
        if (url.scheme != "https" or url.hostname != "api.deepseek.com" or url.path not in ("", "/v1")
                or url.username or url.password or url.query or url.fragment or url.port not in (None, 443)):
            raise ValueError("DEEPSEEK_BASE_URL must be the official HTTPS DeepSeek API endpoint.")
        timeout = int(os.getenv("DEEPSEEK_TIMEOUT_SECONDS", "15"))
        max_output = int(os.getenv("DEEPSEEK_MAX_OUTPUT_TOKENS", "1536"))
        if not settings.deepseek_model.strip() or not 1 <= timeout <= 30 or not 128 <= max_output <= 4096:
            raise ValueError("Invalid DeepSeek model or request limits.")
        return cls(settings.deepseek_api_key.strip(), endpoint, settings.deepseek_model.strip(), timeout, max_output)

    def chat_client(self, timeout: float | None = None):
        return OpenAILike(
            model=self.model, api_key=self.api_key, api_base=self.base_url,
            is_chat_model=True, is_function_calling_model=False, context_window=32768,
            max_tokens=self.max_output_tokens, timeout=timeout or self.timeout, max_retries=0,
            additional_kwargs={"extra_body": {"thinking": {"type": "disabled"}}},
        )
