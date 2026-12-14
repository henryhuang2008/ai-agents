import builtins
import traceback
from collections.abc import Callable

import httpx
import pytest
from langchain_core.messages import AIMessage

from react_support.config import Settings
from react_support.llm.errors import GatewayError
from react_support.llm.gateway import LLMGateway, create_gateway
from react_support.llm.providers._common import LangChainTextAdapter
from react_support.llm.schemas import ChatMessage, ChatResult
from tests.support.fakes import FakeGateway, ScriptedClient


def status_error(status: int, code: str | None = None) -> httpx.HTTPStatusError:
    request = httpx.Request(
        "POST", "https://llm.example/v1/chat/completions", headers={"Authorization": "private-key"}
    )
    error = httpx.HTTPStatusError(
        "raw-provider-secret", request=request,
        response=httpx.Response(status, request=request),
    )
    error.code = code
    return error


@pytest.fixture
def messages() -> list[ChatMessage]:
    return [
        ChatMessage(role="system", content="Follow the text protocol."),
        ChatMessage(role="user", content="Find my order."),
    ]


def gateway_for(
    responses: list[AIMessage | Exception], *, max_retries: int = 2
) -> tuple[LLMGateway, ScriptedClient, list[float]]:
    client = ScriptedClient(responses)
    sleeps: list[float] = []
    times = iter((1.0, 1.25))
    gateway = LLMGateway(
        LangChainTextAdapter(provider="deepseek", model="configured-model", client=client),
        max_retries=max_retries,
        sleeper=sleeps.append,
        timer=lambda: next(times),
    )
    return gateway, client, sleeps


@pytest.mark.parametrize("provider", ["deepseek", "openai"])
def test_routing_forwards_only_selected_provider_settings(
    provider: str, settings_factory: Callable[..., Settings], messages: list[ChatMessage]
) -> None:
    client = ScriptedClient([AIMessage(content="Final Answer: Ready.")])
    constructed: list[dict] = []

    def factory(**kwargs: object) -> ScriptedClient:
        constructed.append(kwargs)
        return client

    settings = settings_factory(
        llm_provider=provider,
        **{f"{provider}_api_key": "selected-demo-key", f"{provider}_model": "selected-model"},
        llm_timeout_seconds=7.5,
    )
    gateway = create_gateway(settings, client_factory=factory)
    result = gateway.generate(messages)
    assert result.provider == provider
    assert result.model == "selected-model"
    assert len(constructed) == 1
    kwargs = constructed[0]
    assert kwargs["api_key"].get_secret_value() == "selected-demo-key"
    assert kwargs["model"] == "selected-model"
    assert kwargs["timeout"] == 7.5
    assert kwargs["max_retries"] == 0
    assert kwargs["streaming"] is False
    assert kwargs["disable_streaming"] is True
    assert "tools" not in kwargs and "tool_choice" not in kwargs
    if provider == "deepseek":
        assert kwargs["base_url"] == "https://api.deepseek.com"
    else:
        assert "base_url" not in kwargs
    if provider == "openai":
        assert kwargs["use_responses_api"] is False


def test_openai_base_url_forwarded_only_when_configured(
    settings_factory: Callable[..., Settings],
) -> None:
    constructed: list[dict] = []

    def factory(**kwargs: object) -> ScriptedClient:
        constructed.append(kwargs)
        return ScriptedClient([])

    create_gateway(
        settings_factory(
            llm_provider="openai",
            openai_api_key="demo-key",
            openai_model="demo-model",
            openai_base_url="https://gateway.example/v1",
        ),
        client_factory=factory,
    )
    assert constructed[0]["base_url"] == "https://gateway.example/v1"


def test_missing_selected_credentials_never_fall_back(
    settings_factory: Callable[..., Settings],
) -> None:
    calls: list[dict] = []
    with pytest.raises(GatewayError) as failure:
        create_gateway(
            settings_factory(openai_api_key="unused-secret", openai_model="unused-model"),
            client_factory=lambda **kwargs: calls.append(kwargs),
        )
    assert failure.value.error.code == "configuration"
    assert "DEEPSEEK_API_KEY" in str(failure.value)
    assert failure.value.provider == "deepseek"
    assert failure.value.attempts == 0
    assert not calls
    assert "unused-secret" not in str(failure.value)


def test_missing_optional_dependency_is_actionable_and_deepseek_still_works(
    monkeypatch: pytest.MonkeyPatch, settings_factory: Callable[..., Settings]
) -> None:
    original_import = builtins.__import__

    def without_openai(name: str, *args: object, **kwargs: object) -> object:
        if name == "langchain_openai":
            raise ModuleNotFoundError("Synthetic missing optional dependency.")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_openai)
    create_gateway(settings_factory(deepseek_api_key="demo-key"))
    with pytest.raises(GatewayError, match="'openai' dependency extra") as failure:
        create_gateway(
            settings_factory(
                llm_provider="openai", openai_api_key="demo-key", openai_model="demo-model"
            )
        )
    assert failure.value.error.code == "configuration"


def test_constructor_failures_do_not_expose_provider_exception(
    settings_factory: Callable[..., Settings],
) -> None:
    def broken_factory(**kwargs: object) -> object:
        raise ValueError("raw-provider-secret")

    with pytest.raises(GatewayError) as failure:
        create_gateway(
            settings_factory(deepseek_api_key="private-key"),
            client_factory=broken_factory,
        )
    formatted = "".join(traceback.format_exception(failure.value))
    assert "raw-provider-secret" not in formatted
    assert "private-key" not in formatted
    assert failure.value.error.code == "configuration"


def test_plain_messages_metadata_usage_and_total_timing(messages: list[ChatMessage]) -> None:
    gateway, client, sleeps = gateway_for(
        [
            AIMessage(
                content="Final Answer: Ready.",
                id="lc_run-not-a-provider-request-id",
                response_metadata={
                    "model_name": "resolved-model",
                    "request_id": "request-1",
                    "token_usage": {
                        "prompt_tokens": 10,
                        "completion_tokens": 5,
                        "total_tokens": 15,
                    },
                },
            )
        ]
    )
    result = gateway.generate(messages)
    assert client.calls == [[message.model_dump() for message in messages]]
    assert result.model == "resolved-model"
    assert result.request_id == "request-1"
    assert result.usage.input_tokens == 10
    assert result.usage.output_tokens == 5
    assert result.usage.total_tokens == 15
    assert result.duration_ms == 250
    assert not sleeps


def test_missing_metadata_is_not_invented(messages: list[ChatMessage]) -> None:
    gateway, _, _ = gateway_for([AIMessage(content="Ready", id="lc_run-1")])
    result = gateway.generate(messages)
    assert result.request_id is None
    assert result.usage is None
    assert result.model == "configured-model"


def test_standardized_usage_wins_and_partial_invalid_counts_are_unknown(
    messages: list[ChatMessage],
) -> None:
    gateway, _, _ = gateway_for(
        [
            AIMessage(
                content="Ready",
                usage_metadata={"input_tokens": 2, "output_tokens": 3, "total_tokens": 5},
                response_metadata={"token_usage": {"prompt_tokens": 99}},
            )
        ]
    )
    assert gateway.generate(messages).usage.input_tokens == 2
    gateway, _, _ = gateway_for(
        [
            AIMessage(
                content="Ready",
                response_metadata={
                    "token_usage": {
                        "prompt_tokens": -1,
                        "completion_tokens": 0,
                        "total_tokens": True,
                    }
                },
            )
        ]
    )
    usage = gateway.generate(messages).usage
    assert usage.input_tokens is None
    assert usage.output_tokens == 0
    assert usage.total_tokens is None


def test_text_blocks_do_not_expose_reasoning(messages: list[ChatMessage]) -> None:
    gateway, _, _ = gateway_for(
        [
            AIMessage(
                content=[
                    {"type": "reasoning", "text": "private reasoning"},
                    {"type": "text", "text": "Final Answer: "},
                    "Ready",
                ],
                additional_kwargs={"reasoning_content": "private reasoning"},
            )
        ]
    )
    result = gateway.generate(messages)
    assert result.text == "Final Answer: Ready"
    assert "private reasoning" not in result.model_dump_json()


@pytest.mark.parametrize(
    "response",
    [
        AIMessage(content=" "),
        AIMessage(content=[{"type": "image", "url": "https://example.com/image"}]),
        AIMessage(content=[{"type": "text", "text": 123}]),
        AIMessage(content="Partial", response_metadata={"finish_reason": "length"}),
        AIMessage(content="Filtered", response_metadata={"finish_reason": "content_filter"}),
        AIMessage(content="Native", response_metadata={"finish_reason": "tool_calls"}),
        AIMessage(content="Native", tool_calls=[{"name": "get_order", "args": {}, "id": "call-1"}]),
        AIMessage(content="Native", additional_kwargs={"function_call": {"name": "get_order"}}),
        AIMessage(
            content="Executed", additional_kwargs={"executed_tools": [{"name": "web_search"}]}
        ),
    ],
)
def test_unusable_or_native_responses_are_not_retried(
    response: AIMessage, messages: list[ChatMessage]
) -> None:
    gateway, client, sleeps = gateway_for([response])
    with pytest.raises(GatewayError) as failure:
        gateway.generate(messages)
    assert failure.value.error.code == "invalid_response"
    assert failure.value.attempts == 1
    assert len(client.calls) == 1
    assert not sleeps


def test_retry_then_success_preserves_messages_and_uses_one_retry_layer(
    messages: list[ChatMessage],
) -> None:
    gateway, client, sleeps = gateway_for(
        [status_error(429), status_error(503), AIMessage(content="Ready")]
    )
    result = gateway.generate(messages)
    assert result.text == "Ready"
    assert len(client.calls) == 3
    assert client.calls[0] == client.calls[1] == client.calls[2]
    assert sleeps == [1.0, 2.0]
    assert result.duration_ms == 250


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, None, "authentication"),
        (403, None, "authentication"),
        (400, "model_decommissioned", "invalid_model"),
        (404, "model_not_found", "invalid_model"),
        (400, None, "invalid_request"),
        (404, None, "invalid_request"),
        (422, None, "invalid_request"),
        (429, "insufficient_quota", "rate_limit"),
    ],
)
def test_permanent_errors_stop_immediately_and_are_redacted(
    status: int, code: str | None, expected: str, messages: list[ChatMessage]
) -> None:
    gateway, client, sleeps = gateway_for([status_error(status, code)])
    with pytest.raises(GatewayError) as failure:
        gateway.generate(messages)
    assert failure.value.error.code == expected
    assert failure.value.error.retryable is False
    assert failure.value.provider == "deepseek"
    assert failure.value.attempts == 1
    assert len(client.calls) == 1
    assert not sleeps
    formatted = "".join(traceback.format_exception(failure.value))
    assert "raw-provider-secret" not in formatted
    assert "private-key" not in formatted


@pytest.mark.parametrize(
    "error",
    [
        status_error(408),
        status_error(409),
        status_error(429),
        status_error(500),
        httpx.ConnectError("private-key"),
        httpx.ReadTimeout("private-key"),
        TimeoutError("private-key"),
    ],
)
def test_transient_failures_exhaust_bounded_budget(
    error: Exception, messages: list[ChatMessage]
) -> None:
    gateway, client, sleeps = gateway_for([error, error, error])
    with pytest.raises(GatewayError) as failure:
        gateway.generate(messages)
    assert failure.value.error.retryable is True
    assert failure.value.attempts == 3
    assert len(client.calls) == 3
    assert sleeps == [1.0, 2.0]
    assert "private-key" not in str(failure.value)


def test_zero_retries_means_one_attempt(messages: list[ChatMessage]) -> None:
    gateway, client, sleeps = gateway_for([status_error(429)], max_retries=0)
    with pytest.raises(GatewayError) as failure:
        gateway.generate(messages)
    assert failure.value.attempts == 1
    assert len(client.calls) == 1
    assert not sleeps


def test_backoff_is_capped(messages: list[ChatMessage]) -> None:
    gateway, client, sleeps = gateway_for([status_error(503)] * 7, max_retries=6)
    with pytest.raises(GatewayError):
        gateway.generate(messages)
    assert len(client.calls) == 7
    assert sleeps == [1.0, 2.0, 4.0, 8.0, 8.0, 8.0]


def test_unexpected_failures_are_safe_and_not_retried(messages: list[ChatMessage]) -> None:
    gateway, client, sleeps = gateway_for([ValueError("raw-provider-secret")])
    with pytest.raises(GatewayError) as failure:
        gateway.generate(messages)
    assert failure.value.error.retryable is False
    assert len(client.calls) == 1
    assert not sleeps
    assert "raw-provider-secret" not in str(failure.value)


@pytest.mark.parametrize("messages", [[], [{"role": "user", "content": "unvalidated"}]])
def test_invalid_inputs_do_not_reach_provider(messages: list) -> None:
    gateway, client, sleeps = gateway_for([])
    with pytest.raises(GatewayError) as failure:
        gateway.generate(messages)
    assert failure.value.error.code == "invalid_request"
    assert failure.value.attempts == 0
    assert not client.calls and not sleeps


def test_fake_gateway_requires_no_keys_or_settings(messages: list[ChatMessage]) -> None:
    expected = ChatResult(text="Ready", provider="deepseek", model="fake-model")
    fake = FakeGateway([expected])
    assert fake.generate(messages) == expected
    assert fake.calls == [tuple(messages)]


@pytest.mark.parametrize("budget", [-1, 1.5, True])
def test_invalid_retry_budgets_are_rejected(budget: object) -> None:
    with pytest.raises(ValueError, match="nonnegative integer"):
        LLMGateway(
            LangChainTextAdapter(provider="deepseek", model="demo-model", client=ScriptedClient([])),
            max_retries=budget,
        )


def test_non_message_response_is_a_permanent_failure(messages: list[ChatMessage]) -> None:
    class MalformedClient:
        def invoke(self, input: list[dict[str, str]]) -> str:
            return "Unexpected raw string instead of an AIMessage."

    gateway = LLMGateway(
        LangChainTextAdapter(provider="deepseek", model="demo-model", client=MalformedClient())
    )
    with pytest.raises(GatewayError) as failure:
        gateway.generate(messages)
    assert failure.value.error.code == "invalid_response"
    assert failure.value.attempts == 1


def test_mismatched_provider_result_is_rejected(messages: list[ChatMessage]) -> None:
    class MisroutedAdapter:
        provider = "deepseek"
        model = "demo-model"

        def generate(self, messages: list[ChatMessage]) -> ChatResult:
            return ChatResult(text="Ready", provider="openai", model="another-model")

    with pytest.raises(GatewayError) as failure:
        LLMGateway(MisroutedAdapter()).generate(messages)
    assert failure.value.error.code == "invalid_response"
    assert failure.value.provider == "deepseek"


def test_rejected_native_tool_generation_is_safe_permanent_response_error(messages):
    gateway, client, sleeps = gateway_for([status_error(400, "tool_use_failed")])
    with pytest.raises(GatewayError) as failure:
        gateway.generate(messages)
    assert failure.value.error.code == "invalid_response"
    assert "text ReAct" in str(failure.value)
    assert "raw-provider-secret" not in str(failure.value)
    assert len(client.calls) == 1 and not sleeps


@pytest.mark.parametrize(
    "header, expected",
    [
        ({"retry-after": "12"}, 12.0),
        ({"retry-after-ms": "2500"}, 2.5),
        ({"retry-after": "9999"}, 60.0),
        ({"retry-after": "NaN"}, 1.0),
        ({"retry-after": "-1"}, 1.0),
        ({"retry-after": "untrusted text"}, 1.0),
    ],
)
def test_provider_retry_after_is_numeric_bounded_and_used_only_for_retryable_errors(
    messages, header, expected
):
    failure = status_error(429)
    failure.response.headers.update(header)
    gateway, client, sleeps = gateway_for([failure, AIMessage(content="Final Answer: Ready.")])
    gateway.generate(messages)
    assert sleeps == [expected] and len(client.calls) == 2
