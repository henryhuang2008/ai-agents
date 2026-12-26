"""Exercise real provider request paths with in-memory HTTP responses."""

import json
from collections.abc import Callable

import httpx
import pytest

from react_support.config import Settings
from react_support.llm.gateway import create_gateway
from react_support.llm.schemas import ChatMessage


@pytest.mark.parametrize("provider", ["deepseek", "openai"])
def test_sdk_transport_uses_plain_chat_and_gateway_retry_only(
    provider: str, settings_factory: Callable[..., Settings]
) -> None:
    if provider == "deepseek":
        from react_support.llm.providers.deepseek import DeepSeekTextClient as client_class
    else:
        client_class = pytest.importorskip("langchain_openai").ChatOpenAI
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(503, json={"error": {"message": "Synthetic unavailable"}})
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "created": 1700000000,
                "model": "resolved-test-model",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "Final Answer: Ready."},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 4, "completion_tokens": 3, "total_tokens": 7},
            },
        )

    sleeps: list[float] = []
    transport = httpx.MockTransport(respond)
    with httpx.Client(transport=transport) as http_client:

        def factory(**kwargs: object) -> object:
            return client_class(**kwargs, http_client=http_client)

        settings = settings_factory(
            llm_provider=provider,
            **{f"{provider}_api_key": "synthetic-key", f"{provider}_model": "configured-model"},
            llm_timeout_seconds=7,
            llm_max_retries=1,
        )
        gateway = create_gateway(settings, client_factory=factory, sleeper=sleeps.append)
        result = gateway.generate([ChatMessage(role="user", content="Find my order.")])
    assert result.text == "Final Answer: Ready."
    assert result.provider == provider
    assert result.model == "resolved-test-model"
    assert result.usage.input_tokens == 4
    assert result.usage.total_tokens == 7
    assert result.duration_ms >= 0
    assert len(requests) == 2
    assert sleeps == [1.0]
    for request in requests:
        body = json.loads(request.content)
        assert request.url.path.endswith("/chat/completions")
        assert body["messages"] == [{"role": "user", "content": "Find my order."}]
        assert body["model"] == "configured-model"
        assert not body.get("stream", False)
        assert "tools" not in body and "tool_choice" not in body and "functions" not in body
        assert "response_format" not in body
        if provider == "deepseek":
            assert request.url.host == "api.deepseek.com"
            assert body["thinking"] == {"type": "disabled"}
        assert request.extensions["timeout"]["read"] == 7
