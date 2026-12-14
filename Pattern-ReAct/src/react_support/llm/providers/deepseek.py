"""DeepSeek plain chat over HTTP; no optional SDK or native tools required."""

from collections.abc import Callable
from contextlib import nullcontext
from typing import cast

import httpx
from langchain_core.messages import AIMessage
from pydantic import SecretStr

from react_support.config import ConfigurationError, Settings
from react_support.llm.errors import invalid_response
from react_support.llm.providers._common import LangChainTextAdapter, TextClient


class DeepSeekTextClient:
    def __init__(
        self,
        *,
        model: str,
        api_key: SecretStr,
        base_url: str,
        timeout: float,
        max_retries: int = 0,
        temperature: float = 0,
        streaming: bool = False,
        disable_streaming: bool = True,
        http_client: httpx.Client | None = None,
    ) -> None:
        if max_retries != 0 or streaming or not disable_streaming:
            raise ValueError("DeepSeek uses non-streaming text with gateway-owned retries.")
        self._model, self._key = model, api_key
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._timeout, self._temperature = timeout, temperature
        self._http_client = http_client

    def invoke(self, input: list[dict[str, str]]) -> AIMessage:
        # Own a short-lived client per request; caller-injected clients stay caller-owned.
        manager = (
            nullcontext(self._http_client) if self._http_client is not None else httpx.Client()
        )
        with manager as client:
            response = client.post(
                self._url,
                headers={"Authorization": "Bearer " + self._key.get_secret_value()},
                json={
                    "model": self._model,
                    "messages": input,
                    "stream": False,
                    "temperature": self._temperature,
                    "thinking": {"type": "disabled"},
                },
                timeout=self._timeout,
                follow_redirects=False,
            )
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                # Keep only a machine code for normalization, never a provider body/message.
                try:
                    body = response.json()
                    detail = body.get("error", body) if isinstance(body, dict) else None
                    exc.code = detail.get("code") if isinstance(detail, dict) else None
                except ValueError:
                    pass
                raise
            body = response.json()
        try:
            choices = body["choices"]
            if not isinstance(choices, list) or len(choices) != 1:
                raise ValueError("Expected one completion.")
            choice = choices[0]
            message = choice["message"]
            if message.get("role") != "assistant":
                raise ValueError("Expected assistant content.")
            if (
                message.get("tool_calls")
                or message.get("function_call")
                or message.get("executed_tools")
                or body.get("executed_tools")
                or choice.get("finish_reason") in {"tool_calls", "function_call"}
            ):
                raise invalid_response(
                    "Native or provider-executed tools are not allowed in this agent."
                )
            if choice.get("finish_reason") != "stop":
                raise invalid_response("DeepSeek returned an incomplete chat response.")
            content = message["content"]
            if not isinstance(content, (str, list)):
                raise ValueError("Expected text content.")
            metadata = {
                "model_name": body.get("model"),
                "request_id": body.get("id"),
                "finish_reason": choice.get("finish_reason"),
                "token_usage": body.get("usage"),
            }
            # reasoning_content is deliberately neither retained nor forwarded.
            return AIMessage(content=content, response_metadata=metadata)
        except (KeyError, IndexError, TypeError, AttributeError, ValueError):
            raise invalid_response("DeepSeek returned an invalid chat response.") from None


def create_adapter(
    settings: Settings,
    *,
    client_factory: Callable[..., object] | None = None,
) -> LangChainTextAdapter:
    if settings.llm_provider != "deepseek":
        raise ConfigurationError("Select LLM_PROVIDER=deepseek before constructing its adapter.")
    settings.validate_for_chat()
    factory = client_factory if client_factory is not None else DeepSeekTextClient
    client = factory(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        timeout=settings.llm_timeout_seconds,
        max_retries=0,
        temperature=0,
        streaming=False,
        disable_streaming=True,
    )
    return LangChainTextAdapter(
        provider="deepseek",
        model=cast(str, settings.deepseek_model),
        client=cast(TextClient, client),
    )
