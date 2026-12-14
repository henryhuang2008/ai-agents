import json

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from openai import APIConnectionError, APITimeoutError, AuthenticationError, BadRequestError, InternalServerError, RateLimitError
from pydantic import BaseModel

from context_engineering.config import Settings
from context_engineering.llm.deepseek import DeepSeekAdapter, LLMRequestError, StructuredOutputError, validated_json


class SequenceClient:
    def __init__(self, outcomes):
        self.outcomes = iter(outcomes)
        self.count = 0
        self.options = {}
        self.seen = []

    def bind_tools(self, tools, **options):
        self.options.update(options)
        return self

    def bind(self, **options):
        self.options.update(options)
        return self

    def invoke(self, messages):
        self.seen.append(list(messages))
        self.count += 1
        outcome = next(self.outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def settings(**values):
    return Settings(_env_file=None, deepseek_api_key="fake-test-key", **values)


def status_error(cls, status):
    response = httpx.Response(status, request=httpx.Request("POST", "https://example.invalid"))
    return cls("private provider body must not escape", response=response, body={"private": "secret"})


@pytest.mark.parametrize("error_class,status", [(RateLimitError, 429), (InternalServerError, 503)])
def test_retry_layer_is_bounded_and_uses_backoff(error_class, status):
    delays = []
    client = SequenceClient([status_error(error_class, status), AIMessage(content="ok")])
    adapter = DeepSeekAdapter(settings(), client=client, sleep=delays.append)
    assert adapter.invoke([HumanMessage(content="test")], purpose="investigation").content == "ok"
    assert client.count == 2 and delays == [0.25]
    assert adapter.calls[-1].attempts == 2


@pytest.mark.parametrize("error_class,status", [(AuthenticationError, 401), (BadRequestError, 400)])
def test_permanent_failure_is_sanitized_and_not_retried(error_class, status):
    client = SequenceClient([status_error(error_class, status)])
    adapter = DeepSeekAdapter(settings(), client=client, sleep=lambda _: pytest.fail("unexpected retry"))
    with pytest.raises(LLMRequestError, match=f"HTTP {status}") as error:
        adapter.invoke([], purpose="investigation")
    assert "private" not in str(error.value)
    assert client.count == 1 and not adapter.calls


@pytest.mark.parametrize("error_class", [APIConnectionError, APITimeoutError])
def test_connection_failure_stops_after_configured_retries(error_class):
    failure = error_class(request=httpx.Request("POST", "https://example.invalid"))
    client = SequenceClient([failure, failure, failure])
    adapter = DeepSeekAdapter(settings(), client=client, sleep=lambda _: None)
    with pytest.raises(LLMRequestError):
        adapter.invoke([], purpose="investigation")
    assert client.count == 3


def test_client_uses_explicit_thinking_mode_and_disables_sdk_retries():
    adapter = DeepSeekAdapter(settings())
    assert adapter.client.extra_body == {"thinking": {"type": "disabled"}}
    assert adapter.client.max_retries == 0
    assert adapter.client.max_tokens == 2048


class Output(BaseModel):
    number: int


def test_invalid_json_gets_one_repair_and_json_mode_is_explicit():
    client = SequenceClient([AIMessage(content="not JSON"), AIMessage(content=json.dumps({"number": 1}))])
    adapter = DeepSeekAdapter(settings(), client=client)
    result = validated_json(adapter, [], Output, purpose="report", max_repairs=1, validate=lambda _: None)
    assert result.number == 1 and client.count == 2
    assert client.options["response_format"] == {"type": "json_object"}


def test_semantically_invalid_output_is_never_accepted():
    client = SequenceClient([AIMessage(content='{"number": 1}'), AIMessage(content='{"number": 1}')])
    adapter = DeepSeekAdapter(settings(), client=client)
    def reject(_):
        raise ValueError("wrong evidence")
    with pytest.raises(StructuredOutputError):
        validated_json(adapter, [], Output, purpose="report", max_repairs=1, validate=reject)
    assert client.count == 2


def test_large_invalid_draft_is_not_replayed_into_repair_context():
    client = SequenceClient([AIMessage(content="invalid-draft" * 5000), AIMessage(content='{"number": 1}')])
    adapter = DeepSeekAdapter(settings(), client=client)
    assert validated_json(adapter, [], Output, purpose="report", max_repairs=1, validate=lambda _: None).number == 1
    assert all("invalid-draft" not in str(message.content) for message in client.seen[1])
    assert len(str(client.seen[1])) < 2000
