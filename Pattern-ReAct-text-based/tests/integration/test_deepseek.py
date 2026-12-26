"""DeepSeek HTTP transport and validation, using no live keys or requests."""

import builtins
import json

import httpx
import pytest
from pydantic import ValidationError

from react_support.config import ConfigurationError
from react_support.llm.errors import GatewayError
from react_support.llm.gateway import create_gateway
from react_support.llm.providers.deepseek import DeepSeekTextClient
from react_support.llm.schemas import ChatMessage


def completion(**updates):
    body = {
        "id": "request-deepseek-test",
        "model": "resolved-deepseek-model",
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "Final Answer: Ready.",
                    "reasoning_content": "private-reasoning-body",
                },
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 9, "completion_tokens": 4, "total_tokens": 13},
    }
    body.update(updates)
    return body


def gateway_with_transport(settings, respond, sleeps):
    client = httpx.Client(transport=httpx.MockTransport(respond))
    gateway = create_gateway(
        settings,
        client_factory=lambda **kwargs: DeepSeekTextClient(**kwargs, http_client=client),
        sleeper=sleeps.append,
    )
    return gateway, client


def test_deepseek_is_default_without_other_chat_keys(settings_factory):
    settings = settings_factory(deepseek_api_key="deepseek-test-key")
    settings.validate_for_chat()
    assert settings.llm_provider == "deepseek" and settings.chat_model == "deepseek-flash"
    assert settings.openai_api_key is None
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json=completion())

    gateway, client = gateway_with_transport(settings, respond, [])
    with client:
        result = gateway.generate([ChatMessage(role="user", content="Find my order.")])
        assert not client.is_closed  # Caller-injected transport remains caller-owned.
    assert result.provider == "deepseek" and result.model == "resolved-deepseek-model"
    assert result.request_id == "request-deepseek-test" and result.usage.total_tokens == 13
    assert "private-reasoning-body" not in result.model_dump_json()
    request = requests[0]
    assert str(request.url) == "https://api.deepseek.com/chat/completions"
    assert request.headers["authorization"] == "Bearer deepseek-test-key"
    body = json.loads(request.content)
    assert body == {
        "model": "deepseek-flash",
        "messages": [{"role": "user", "content": "Find my order."}],
        "stream": False,
        "temperature": 0,
        "thinking": {"type": "disabled"},
    }


@pytest.mark.parametrize(
    "finish", ["length", "content_filter", "insufficient_system_resource", None]
)
def test_incomplete_deepseek_output_is_not_accepted(settings_factory, finish):
    body = completion(
        choices=[
            {"message": {"role": "assistant", "content": "Partial answer"}, "finish_reason": finish}
        ]
    )
    gateway, client = gateway_with_transport(
        settings_factory(deepseek_api_key="fake"), lambda _: httpx.Response(200, json=body), []
    )
    with client, pytest.raises(GatewayError) as error:
        gateway.generate([ChatMessage(role="user", content="Help")])
    assert error.value.error.code == "invalid_response" and not error.value.error.retryable


@pytest.mark.parametrize(
    "field,value",
    [
        (
            "tool_calls",
            [
                {
                    "id": "call-test",
                    "type": "function",
                    "function": {"name": "get_order", "arguments": "{}"},
                }
            ],
        ),
        ("function_call", {"name": "get_order", "arguments": "{}"}),
        ("executed_tools", [{"name": "get_order"}]),
    ],
)
def test_native_or_provider_executed_tools_are_rejected(settings_factory, field, value):
    body = completion(
        choices=[
            {
                "message": {"role": "assistant", "content": None, field: value},
                "finish_reason": "stop",
            }
        ]
    )
    gateway, client = gateway_with_transport(
        settings_factory(deepseek_api_key="fake"), lambda _: httpx.Response(200, json=body), []
    )
    with client, pytest.raises(GatewayError) as error:
        gateway.generate([ChatMessage(role="user", content="Help")])
    assert error.value.error.code == "invalid_response"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"choices": []},
        {"choices": [{}]},
        {
            "choices": [
                {"message": {"role": "user", "content": "wrong-role"}, "finish_reason": "stop"}
            ]
        },
    ],
)
def test_malformed_success_responses_fail_safely(settings_factory, body):
    gateway, client = gateway_with_transport(
        settings_factory(deepseek_api_key="fake"), lambda _: httpx.Response(200, json=body), []
    )
    with client, pytest.raises(GatewayError) as error:
        gateway.generate([ChatMessage(role="user", content="Help")])
    assert error.value.error.code == "invalid_response"


@pytest.mark.parametrize(
    "status,code,expected",
    [
        (401, "invalid_api_key", "authentication"),
        (402, "insufficient_balance", "rate_limit"),
        (400, "model_not_found", "invalid_model"),
        (429, "insufficient_quota", "rate_limit"),
    ],
)
def test_deepseek_permanent_errors_do_not_retry_or_leak_bodies(
    settings_factory, status, code, expected
):
    requests = []
    sleeps = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            status, json={"error": {"code": code, "message": "private-server-details"}}
        )

    gateway, client = gateway_with_transport(
        settings_factory(deepseek_api_key="private-key"), respond, sleeps
    )
    with client, pytest.raises(GatewayError) as error:
        gateway.generate([ChatMessage(role="user", content="Help")])
    assert error.value.error.code == expected and not error.value.error.retryable
    assert len(requests) == 1 and not sleeps
    assert "private-key" not in str(error.value) and "private-server-details" not in str(
        error.value
    )


def test_rate_limit_retry_after_uses_only_gateway_retry_layer(settings_factory):
    requests = []
    sleeps = []

    def respond(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(
                429, headers={"Retry-After": "4"}, json={"error": {"code": "rate_limit"}}
            )
        return httpx.Response(200, json=completion())

    gateway, client = gateway_with_transport(
        settings_factory(deepseek_api_key="fake"), respond, sleeps
    )
    with client:
        assert gateway.generate([ChatMessage(role="user", content="Help")]).provider == "deepseek"
    assert len(requests) == 2 and sleeps == [4.0]


def test_timeout_is_normalized_with_bounded_retry_count(settings_factory):
    calls = []

    def respond(request):
        calls.append(request)
        raise httpx.ReadTimeout("private-timeout-message", request=request)

    gateway, client = gateway_with_transport(
        settings_factory(deepseek_api_key="fake", llm_max_retries=1), respond, []
    )
    with client, pytest.raises(GatewayError) as error:
        gateway.generate([ChatMessage(role="user", content="Help")])
    assert error.value.error.code == "timeout" and len(calls) == 2
    assert "private-timeout-message" not in str(error.value)


def test_redirects_are_not_followed_with_credentials(settings_factory):
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(307, headers={"Location": "https://unexpected.example/chat"})

    gateway, client = gateway_with_transport(settings_factory(deepseek_api_key="fake"), respond, [])
    with client, pytest.raises(GatewayError):
        gateway.generate([ChatMessage(role="user", content="Help")])
    assert len(requests) == 1 and requests[0].url.host == "api.deepseek.com"


@pytest.mark.parametrize(
    "endpoint",
    ["", "not-a-url", "https://user:secret@example.com", "https://example.com?key=secret"],
)
def test_deepseek_endpoint_validation_is_safe(settings_factory, endpoint):
    with pytest.raises(ConfigurationError) as error:
        settings_factory(
            deepseek_api_key="private-key", deepseek_base_url=endpoint
        ).validate_for_chat()
    assert "DEEPSEEK_BASE_URL" in str(error.value) and "private-key" not in str(error.value)
    assert "=secret" not in str(error.value)


def test_deepseek_constructor_needs_no_optional_sdk_or_http_client(settings_factory, monkeypatch):
    original = builtins.__import__

    def imports(name, *args, **kwargs):
        if name.startswith(("langchain_openai", "openai")):
            raise AssertionError("DeepSeek must not initialize another provider's SDK")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", imports)
    monkeypatch.setattr(
        httpx, "Client", lambda *a, **k: pytest.fail("HTTP client created during passive setup")
    )
    assert create_gateway(settings_factory(deepseek_api_key="fake")) is not None


@pytest.mark.parametrize(
    "provider,model",
    [("deepseek", "deepseek-test"), ("openai", "openai-test")],
)
def test_selected_chat_model_metadata_is_provider_independent(settings_factory, provider, model):
    settings = settings_factory(llm_provider=provider, **{provider + "_model": model})
    assert settings.chat_model == model


def test_deepseek_secret_validation_hides_bad_input(settings_factory):
    with pytest.raises(ValidationError) as error:
        settings_factory(deepseek_api_key={"value": "private-key"})
    assert "private-key" not in str(error.value)
