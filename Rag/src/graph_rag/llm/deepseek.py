"""Private wrapper around the maintained LlamaIndex DeepSeek integration."""

import json
from typing import TypeVar

import httpx
from llama_index.core.llms import ChatMessage
from llama_index.llms.deepseek import DeepSeek
from pydantic import BaseModel, ValidationError

from graph_rag.config import ConfigurationError, Settings
from graph_rag.llm.transport import ProviderResponseError, request_with_retries

ResponseT = TypeVar("ResponseT", bound=BaseModel)


class DeepSeekClient:
    def __init__(self, settings: Settings, *, transport: httpx.BaseTransport | None = None):
        if settings.deepseek_api_key is None or settings.deepseek_model is None:
            raise ConfigurationError("Missing required settings: DEEPSEEK_API_KEY, DEEPSEEK_MODEL")
        self._settings = settings
        self._http = httpx.Client(
            timeout=settings.deepseek_timeout_seconds, transport=transport, follow_redirects=False
        )
        # Disable SDK and LlamaIndex retries; this wrapper owns the one bounded retry loop.
        self._llm = DeepSeek(
            model=settings.deepseek_model,
            api_key=settings.deepseek_api_key.get_secret_value(),
            api_base=str(settings.deepseek_base_url).rstrip("/"),
            timeout=settings.deepseek_timeout_seconds,
            max_retries=0,
            max_tokens=settings.deepseek_max_output_tokens,
            temperature=0,
            is_function_calling_model=False,
            http_client=self._http,
            additional_kwargs={"extra_body": {"thinking": {"type": "disabled"}}},
        )
        self.usage: dict[str, int] = dict(requests=0, retries=0, request_ms=0)

    def __repr__(self) -> str:
        return f"DeepSeekClient(model={self._settings.deepseek_model!r})"

    def available_models(self) -> list[str]:
        def operation():
            response = self._http.get(
                str(self._settings.deepseek_base_url).rstrip("/") + "/models",
                headers={
                    "Authorization": "Bearer " + self._settings.deepseek_api_key.get_secret_value()
                },
            )
            response.raise_for_status()
            return response

        response = request_with_retries(
            "DeepSeek", operation, self._settings.deepseek_max_retries, metrics=self.usage
        )
        try:
            return [item["id"] for item in response.json()["data"]]
        except (KeyError, TypeError, ValueError):
            raise ProviderResponseError("DeepSeek returned an invalid model catalog") from None

    def _chat(self, prompt: str, *, json_mode: bool) -> str:
        kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
        messages = [
            ChatMessage(
                role="system",
                content="Return a JSON object only." if json_mode else "Answer concisely.",
            ),
            ChatMessage(role="user", content=prompt),
        ]
        response = request_with_retries(
            "DeepSeek",
            lambda: self._llm.chat(messages, **kwargs),
            self._settings.deepseek_max_retries,
            metrics=self.usage,
        )
        raw = response.raw
        if isinstance(raw, BaseModel):
            raw = raw.model_dump()
        if isinstance(raw, dict):
            choices = raw.get("choices", [])
            if choices and choices[0].get("finish_reason") != "stop":
                raise ProviderResponseError("DeepSeek response did not finish normally")
            for key, value in raw.get("usage", {}).items():
                if type(value) is int and value >= 0:
                    self.usage[key] = self.usage.get(key, 0) + value
        content = response.message.content
        if not content or not content.strip():
            raise ProviderResponseError("DeepSeek returned empty answer content")
        return content

    def complete(self, prompt: str) -> str:
        return self._chat(prompt, json_mode=False)

    def complete_json(self, prompt: str, schema: type[ResponseT]) -> ResponseT:
        text = self._chat(
            prompt
            + "\nReturn JSON conforming to this schema:\n"
            + json.dumps(schema.model_json_schema()),
            json_mode=True,
        )
        try:
            return schema.model_validate_json(text)
        except ValidationError:
            raise ProviderResponseError("DeepSeek JSON failed the application schema") from None

    def close(self) -> None:
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        self.close()
