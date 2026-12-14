"""Configuration boundaries required before wiring a model or CLI."""

import pytest
from pydantic import ValidationError

from business_skill_runner.config import ConfigurationError, load_settings


def test_rule_and_mcp_configuration_needs_no_model_credentials():
    settings = load_settings({})
    assert str(settings.mcp_sse_url) == "http://127.0.0.1:8000/sse"
    assert settings.llm_model is None
    assert settings.llm_provider is None
    with pytest.raises(ConfigurationError, match="LLM_PROVIDER"):
        settings.require_llm()


def test_model_id_must_be_explicit():
    settings = load_settings({"LLM_PROVIDER": "chosen-provider"})
    with pytest.raises(ConfigurationError, match="LLM_MODEL"):
        settings.require_llm()


def test_credentials_are_not_in_repr_or_serialized_settings():
    settings = load_settings({"LLM_API_KEY": "private-test-value", "LLM_PROVIDER": "chosen-provider", "LLM_MODEL": "test-model"})
    settings.require_llm()
    assert "private-test-value" not in repr(settings)
    assert "private-test-value" not in settings.model_dump_json()


def test_explicit_url_overrides_environment():
    settings = load_settings({"MCP_SSE_URL": "http://localhost:8001/sse"}, mcp_url="http://localhost:9000/sse")
    assert str(settings.mcp_sse_url) == "http://localhost:9000/sse"


@pytest.mark.parametrize("url", ["file:///tmp/records.json", "not-a-url", ""])
def test_invalid_explicit_url_is_rejected(url):
    with pytest.raises(ValidationError):
        load_settings({}, mcp_url=url)


def test_local_provider_does_not_require_an_api_key():
    settings = load_settings({"LLM_PROVIDER": "local-provider", "LLM_MODEL": "local-model"})
    settings.require_llm()
    assert settings.llm_api_key is None


def test_none_provider_keeps_agent_mode_disabled():
    with pytest.raises(ConfigurationError, match="LLM_PROVIDER"):
        load_settings({"LLM_PROVIDER": "none"}).require_llm()


@pytest.mark.parametrize("value", ["not-json", "[]", "null"])
def test_options_must_be_a_json_object(value):
    with pytest.raises(ConfigurationError, match="JSON object"):
        load_settings({"LLM_OPTIONS": value})


@pytest.mark.parametrize("key", ["model", "model_provider", "api_key", "base_url", "configurable_fields", "config_prefix"])
def test_options_cannot_override_selection_or_credentials(key):
    import json

    settings = load_settings({
        "LLM_PROVIDER": "chosen-provider", "LLM_MODEL": "test-model",
        "LLM_OPTIONS": json.dumps({key: "override"}),
    })
    with pytest.raises(ConfigurationError, match="cannot override"):
        settings.require_llm()
