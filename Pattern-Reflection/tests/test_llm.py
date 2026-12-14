from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage
from pydantic import SecretStr, ValidationError

from reflection_agent.core.config import Settings
from reflection_agent.core.schemas import Draft, Request, Review
from reflection_agent.integrations.deepseek import DeepSeek, LLMError


@pytest.fixture
def fake_client(monkeypatch):
    client = Mock()
    client.bind.return_value = client
    factory = Mock(return_value=client)
    monkeypatch.setattr("reflection_agent.integrations.deepseek.ChatDeepSeek", factory)
    return factory, client


def test_lazy_client_and_single_sdk_retry_budget(fake_client):
    factory, client = fake_client
    settings = Settings(deepseek_api_key=SecretStr("test-secret"), max_retries=1)
    model = DeepSeek(settings)
    factory.assert_not_called()
    client.invoke.return_value = AIMessage(content='{"intent":"tracking","order_id":"ORD1001"}')
    assert model.understand("where is it?").intent == "tracking"
    assert factory.call_args.kwargs["max_retries"] == 1
    assert client.invoke.call_count == 1
    client.bind.assert_called_once_with(response_format={"type": "json_object"})
    assert "test-secret" not in repr(settings)
    assert "deepseek_api_key" not in settings.model_dump()


@pytest.mark.parametrize(
    "content",
    [
        "",
        "not json",
        '```json\n{"intent":"tracking"}\n```',
        '{"intent":"tracking",',
        '{"intent":"tracking","price":12}',
        '{"intent":"tracking","refund_requested":"yes"}',
        '{"intent":"tracking","requested_refund":-1}',
    ],
)
def test_invalid_extraction_is_explicit(fake_client, content):
    _, client = fake_client
    client.invoke.return_value = AIMessage(content=content)
    model = DeepSeek(Settings(deepseek_api_key=SecretStr("test-key")))
    with pytest.raises(LLMError, match="understand failed"):
        model.understand("question")
    assert client.invoke.call_count == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"response_metadata": {"finish_reason": "length"}},
        {"additional_kwargs": {"refusal": "refused"}},
        {"tool_calls": [{"name": "other", "args": {}, "id": "1"}]},
    ],
)
def test_truncation_refusal_and_unexpected_tool_calls_fail(fake_client, changes):
    _, client = fake_client
    client.invoke.return_value = AIMessage(content='{"intent":"tracking"}', **changes)
    with pytest.raises(LLMError):
        DeepSeek(Settings(deepseek_api_key=SecretStr("test-key"))).understand("question")


def test_missing_key_and_upstream_error_are_sanitized(fake_client):
    factory, client = fake_client
    with pytest.raises(LLMError):
        DeepSeek(Settings()).understand("question")
    factory.assert_not_called()
    client.invoke.side_effect = RuntimeError("secret upstream prompt/key")
    with pytest.raises(LLMError) as error:
        DeepSeek(Settings(deepseek_api_key=SecretStr("test-key"))).understand("question")
    assert "secret" not in str(error.value)
    assert client.invoke.call_count == 1


def test_review_consistency_and_no_revision_after_pass():
    with pytest.raises(ValidationError):
        Review(passed=False, issues=[])
    with pytest.raises(ValidationError):
        Request.model_validate({"intent": "tracking", "condition": "unopened"})
    with pytest.raises(LLMError, match="failed review"):
        DeepSeek(Settings()).revise(
            "snapshot",
            Draft(answer="text", covered_options=[], next_step="explain_options"),
            Review(passed=True, issues=[]),
        )


def test_settings_bounds_and_environment_mapping():
    settings = Settings.from_env({"DEEPSEEK_MAX_RETRIES": "0", "REFLECTION_MAX_REVISIONS": "1"})
    assert settings.max_retries == 0 and settings.max_revisions == 1
    with pytest.raises(ValidationError):
        Settings(max_revisions=3)
    with pytest.raises(ValidationError):
        Settings(timeout_seconds=float("inf"))
