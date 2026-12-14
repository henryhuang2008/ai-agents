"""Check LangChain boundaries with fake clients, never a live provider."""

import json
from collections import deque
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import SecretStr, ValidationError

from routing_classification.core.config import Settings
from routing_classification.core.errors import WorkflowError
from routing_classification.integrations import llm
from routing_classification.integrations.llm import LLMClient
from routing_classification.tools.orders import get_order
from tests.fakes import call, ready


class Client:
    def __init__(self, *responses: AIMessage | Exception) -> None:
        self.responses = deque(responses)
        self.bindings: list[dict[str, Any]] = []
        self.tools: list[list] = []
        self.messages: list[list] = []

    def bind(self, **kwargs: Any) -> "Client":
        self.bindings.append(kwargs)
        return self

    def bind_tools(self, tools: list) -> "Client":
        self.tools.append(tools)
        return self

    def invoke(self, messages: list) -> AIMessage:
        self.messages.append(messages)
        result = self.responses.popleft()
        if isinstance(result, Exception):
            raise result
        return result


def test_default_adapter_uses_configured_model_with_finite_timeout_and_no_retries(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.llm_api_key = SecretStr("sentinel-key")
    client = Client(AIMessage(content=json.dumps(ready("order_status"))))
    constructed = []

    def factory(**kwargs: Any) -> Client:
        constructed.append(kwargs)
        return client

    monkeypatch.setattr(llm, "ChatDeepSeek", factory)
    model = LLMClient(settings)
    result = model.classify("Where is ORD-1001?")
    assert result.is_safe and model.model_calls == 1
    assert constructed[0]["model"] == settings.llm_model
    assert constructed[0]["base_url"] == str(settings.llm_base_url)
    assert constructed[0]["timeout"] == 30 and constructed[0]["max_retries"] == 0
    assert client.bindings == [{"response_format": {"type": "json_object"}}]
    assert isinstance(client.messages[0][0], SystemMessage)
    assert isinstance(client.messages[0][1], HumanMessage)
    assert "is_safe" in client.messages[0][0].content
    assert "sentinel-key" not in settings.model_dump_json()


def test_only_selected_agent_tool_is_bound(settings: Settings) -> None:
    client = Client(call("get_order", {"order_id": "ORD-1001"}))
    model = LLMClient(settings)
    model._client = client
    reply = model.respond([HumanMessage(content="Where is ORD-1001?")], get_order)
    assert reply.tool_calls[0]["name"] == "get_order"
    assert client.tools == [[get_order]] and model.model_calls == 1


@pytest.mark.parametrize(
    "reply",
    [
        AIMessage(content='{"is_safe": true}'),
        AIMessage(
            content=json.dumps(ready("order_status")), response_metadata={"finish_reason": "length"}
        ),
        AIMessage(
            content=json.dumps(ready("order_status")), additional_kwargs={"refusal": "Refused"}
        ),
        call("get_order", {"order_id": "ORD-1001"}),
    ],
)
def test_bad_classifier_output_has_no_repair_or_extra_guardrail_call(
    settings: Settings, reply: AIMessage
) -> None:
    model = LLMClient(settings)
    model._client = Client(reply)
    with pytest.raises(WorkflowError) as error:
        model.classify("Where is ORD-1001?")
    assert error.value.code == "invalid_classification" and model.model_calls == 1


def test_missing_key_is_local_and_has_no_provider_attempt(settings: Settings) -> None:
    model = LLMClient(settings)
    with pytest.raises(WorkflowError) as error:
        model.classify("Where is ORD-1001?")
    assert error.value.code == "missing_api_key" and model.model_calls == 0


@pytest.mark.parametrize("operation", ["classifier", "agent"])
def test_provider_errors_are_sanitized_without_retry(settings: Settings, operation: str) -> None:
    model = LLMClient(settings)
    model._client = Client(RuntimeError("sentinel-secret-upstream"))
    with pytest.raises(WorkflowError) as error:
        if operation == "classifier":
            model.classify("Where is ORD-1001?")
        else:
            model.respond([HumanMessage(content="Order")], get_order)
    assert error.value.code == "model_failure" and "sentinel" not in str(error.value)
    assert model.model_calls == 1


def test_settings_precedence_and_invalid_url_do_not_expose_credentials(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / ".env"
    path.write_text("LLM_API_KEY=file-key\n", encoding="utf-8")
    monkeypatch.setenv("LLM_API_KEY", "process-key")
    settings = Settings(env_file=path)
    assert settings.llm_api_key is not None
    assert settings.llm_api_key.get_secret_value() == "process-key"
    assert "process-key" not in repr(settings) + settings.model_dump_json()
    with pytest.raises(ValidationError):
        Settings(env_file=None, llm_base_url="https://user:secret@api.deepseek.com")


def test_injected_chat_model_does_not_construct_the_default_provider(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typing import cast

    from langchain_core.language_models import BaseChatModel

    client = Client(
        AIMessage(content=json.dumps(ready("order_status"))),
        call("get_order", {"order_id": "ORD-1001"}),
    )

    def forbidden(_: Settings) -> None:
        raise AssertionError("An injected chat model must bypass the default provider.")

    monkeypatch.setattr(llm, "create_chat_model", forbidden)
    model = LLMClient(settings, chat_model=cast(BaseChatModel, client))
    assert settings.llm_api_key is None
    assert model.classify("Where is ORD-1001?").is_safe
    assert model.respond([HumanMessage(content="Order")], get_order).tool_calls
    assert model.model_calls == 2


def test_legacy_environment_configuration_remains_compatible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "legacy-key")
    monkeypatch.setenv("DEEPSEEK_MODEL", "legacy-model")
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://legacy.example.test/v1")
    monkeypatch.setenv("DEEPSEEK_TIMEOUT_SECONDS", "15")
    settings = Settings(env_file=None)
    assert settings.llm_api_key is not None
    assert settings.llm_api_key.get_secret_value() == "legacy-key"
    assert settings.llm_model == "legacy-model"
    assert str(settings.llm_base_url) == "https://legacy.example.test/v1"
    assert settings.llm_timeout_seconds == 15
    assert "legacy-key" not in settings.model_dump_json()


def test_generic_environment_names_take_priority_in_the_same_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "legacy-key")
    monkeypatch.setenv("LLM_API_KEY", "generic-key")
    monkeypatch.setenv("DEEPSEEK_MODEL", "legacy-model")
    monkeypatch.setenv("LLM_MODEL", "generic-model")
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://legacy.example.test")
    monkeypatch.setenv("LLM_BASE_URL", "https://generic.example.test")
    monkeypatch.setenv("DEEPSEEK_TIMEOUT_SECONDS", "15")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "20")
    settings = Settings(env_file=None)
    assert settings.llm_api_key is not None
    assert settings.llm_api_key.get_secret_value() == "generic-key"
    assert settings.llm_model == "generic-model"
    assert str(settings.llm_base_url) == "https://generic.example.test/"
    assert settings.llm_timeout_seconds == 20
