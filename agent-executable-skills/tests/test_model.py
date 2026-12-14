"""Construction is explicit and does not fall back to another model provider."""

from unittest.mock import Mock

import pytest

from business_skill_runner.agent.model import create_chat_model
from business_skill_runner.config import ConfigurationError, load_settings


@pytest.mark.parametrize("provider", ["deepseek", "anthropic", "ollama", "another-provider"])
def test_provider_selection_is_passed_through_without_defaults(monkeypatch, provider):
    factory = Mock()
    monkeypatch.setattr("langchain.chat_models.init_chat_model", factory)
    settings = load_settings({"LLM_PROVIDER": provider, "LLM_MODEL": "chosen-model"})
    assert create_chat_model(settings) is factory.return_value
    factory.assert_called_once_with(model="chosen-model", model_provider=provider)


def test_optional_credentials_endpoint_and_provider_options_are_forwarded(monkeypatch):
    factory = Mock()
    monkeypatch.setattr("langchain.chat_models.init_chat_model", factory)
    settings = load_settings({
        "LLM_PROVIDER": "chosen-provider",
        "LLM_API_KEY": "test-key",
        "LLM_MODEL": "test-model",
        "LLM_BASE_URL": "https://provider.example/v1",
        "LLM_OPTIONS": '{"temperature": 0.2, "timeout": 15}',
    })
    create_chat_model(settings)
    factory.assert_called_once_with(
        model="test-model", model_provider="chosen-provider", api_key="test-key",
        base_url="https://provider.example/v1", temperature=0.2, timeout=15,
    )


def test_missing_provider_integration_has_actionable_error(monkeypatch):
    factory = Mock(side_effect=ImportError("integration unavailable"))
    monkeypatch.setattr("langchain.chat_models.init_chat_model", factory)
    with pytest.raises(ConfigurationError, match="integration package"):
        create_chat_model(load_settings({"LLM_PROVIDER": "chosen-provider", "LLM_MODEL": "test-model"}))
