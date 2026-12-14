import asyncio
import json
from dataclasses import replace

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.core.config import get_settings
from app.llm.errors import GatewayError
from app.llm.gateway import LLMGateway, normalize_response
from app.llm.langchain_adapter import GatewayChatModel
from app.llm.registry import ModelProfile, resolve_model
from app.llm.schemas import ModelRequest


def payload(content="ok", calls=None, reason=None):
    return {
        "choices": [
            {
                "finish_reason": reason or ("tool_calls" if calls else "stop"),
                "message": {
                    "role": "assistant",
                    "content": content,
                    "tool_calls": calls,
                    "reasoning_content": "private-deliberation",
                },
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }


def tool_call(arguments='{"query":"timeout"}'):
    return {
        "id": "call-1",
        "type": "function",
        "function": {"name": "search_logs", "arguments": arguments},
    }


def test_normalization_preserves_public_fields_only():
    result = normalize_response(payload(calls=[tool_call()]))
    assert result.tool_calls[0].arguments == {"query": "timeout"}
    assert result.tool_calls[0].id == "call-1"
    assert result.usage.total_tokens == 15
    assert "private-deliberation" not in result.model_dump_json()
    missing = normalize_response(
        {"choices": [{"finish_reason": "stop", "message": {"content": "ok"}}]}
    )
    assert missing.usage.input_tokens is None


@pytest.mark.parametrize(
    "data",
    [
        payload(calls=[tool_call("not-json")]),
        payload(calls=[tool_call("[]")]),
        payload(calls=[tool_call(), tool_call()]),
        payload(reason="length"),
        {"choices": []},
        payload(calls=[tool_call()], reason="stop"),
    ],
)
def test_invalid_responses_fail_without_execution(data):
    with pytest.raises(GatewayError, match="incomplete|invalid"):
        normalize_response(data)


def test_registry_and_capabilities():
    settings = get_settings().model_copy(update={"deepseek_api_key": "unused"})
    with pytest.raises(GatewayError, match="not enabled"):
        resolve_model(settings, provider="openai", model="openai/not-enabled", require_key=False)
    with pytest.raises(GatewayError, match="DEEPSEEK_API_KEY"):
        resolve_model(get_settings())
    profile = ModelProfile("deepseek", "deepseek/deepseek-chat", "https://api.deepseek.com")
    with pytest.raises(GatewayError, match="tool calls"):
        LLMGateway(replace(profile, tool_calling=False)).parameters(
            ModelRequest(messages=[], tools=[{}]), stream=False
        )
    with pytest.raises(GatewayError, match="streaming"):
        LLMGateway(replace(profile, streaming=False)).parameters(
            ModelRequest(messages=[]), stream=True
        )


def test_retries_are_centralized_and_errors_are_redacted():
    profile = ModelProfile(
        "deepseek", "deepseek/deepseek-chat", "https://api.deepseek.com", api_key="secret-sentinel"
    )
    seen = []

    async def transient(**kwargs):
        seen.append(kwargs)
        if len(seen) == 1:
            raise TimeoutError("secret-sentinel in provider details")
        return payload()

    observed = []
    gateway = LLMGateway(
        profile,
        max_retries=1,
        transport=transient,
        observer=lambda attempt, state, *rest: observed.append((attempt, state)),
    )
    assert asyncio.run(gateway.complete(ModelRequest(messages=[]))).text == "ok"
    assert len(seen) == 2 and all(request["num_retries"] == 0 for request in seen)
    assert observed == [(1, "started"), (1, "failed"), (2, "started"), (2, "succeeded")]

    class AuthFailure(Exception):
        status_code = 401

    count = 0

    async def auth_failure(**kwargs):
        nonlocal count
        count += 1
        raise AuthFailure("secret-sentinel")

    with pytest.raises(GatewayError) as exc:
        asyncio.run(LLMGateway(profile, transport=auth_failure).complete(ModelRequest(messages=[])))
    assert count == 1 and exc.value.code == "provider_auth"
    assert "secret-sentinel" not in str(exc.value)
    assert "secret-sentinel" not in repr(profile)


def test_stream_assembles_tools_and_ignores_private_fields():
    profile = ModelProfile("deepseek", "deepseek/deepseek-chat", "https://api.deepseek.com")

    async def chunks():
        yield {"choices": [{"delta": {"reasoning_content": "private-deliberation"}}]}
        yield {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "call-1",
                                "function": {"name": "search_logs", "arguments": '{"query":'},
                            }
                        ]
                    }
                }
            ]
        }
        yield {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [{"index": 0, "function": {"arguments": '"timeout"}'}}]
                    },
                    "finish_reason": "tool_calls",
                }
            ]
        }
        yield {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 4}}

    async def transport(**kwargs):
        return chunks()

    async def collect():
        return [
            item
            async for item in LLMGateway(profile, transport=transport).stream(
                ModelRequest(messages=[])
            )
        ]

    events = asyncio.run(collect())
    assert events[-1].response.tool_calls[0].arguments == {"query": "timeout"}
    assert events[-1].response.usage.output_tokens == 4
    assert "private-deliberation" not in json.dumps([event.model_dump() for event in events])


def test_partial_stream_is_not_retried():
    count = 0

    async def chunks():
        yield {"choices": [{"delta": {"content": "Partial result"}}]}
        raise TimeoutError("unavailable")

    async def transport(**kwargs):
        nonlocal count
        count += 1
        return chunks()

    async def collect():
        return [
            item
            async for item in LLMGateway(
                ModelProfile("deepseek", "deepseek/deepseek-chat", "https://api.deepseek.com"),
                transport=transport,
            ).stream(ModelRequest(messages=[]))
        ]

    with pytest.raises(GatewayError) as exc:
        asyncio.run(collect())
    assert exc.value.code == "stream_interrupted" and count == 1


def test_langchain_adapter_preserves_tool_result_ids():
    requests = []

    async def transport(**kwargs):
        requests.append(kwargs)
        return payload()

    model = GatewayChatModel(
        gateway=LLMGateway(
            ModelProfile("deepseek", "deepseek/deepseek-chat", "https://api.deepseek.com"),
            transport=transport,
        )
    )
    response = model.invoke(
        [
            HumanMessage(content="Investigate"),
            AIMessage(content="", tool_calls=[{"id": "call-1", "name": "search_logs", "args": {}}]),
            ToolMessage(content='{"items":[]}', tool_call_id="call-1"),
        ]
    )
    assert response.content == "ok"
    assert requests[0]["messages"][-1]["tool_call_id"] == "call-1"
    assert requests[0]["messages"][-2]["tool_calls"][0]["id"] == "call-1"
