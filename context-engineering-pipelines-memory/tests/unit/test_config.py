from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from context_engineering.bootstrap import prepare_foundation
from context_engineering.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def test_offline_defaults_do_not_require_secrets():
    settings = Settings(_env_file=None)
    assert settings.deepseek_model == "deepseek-flash"
    with pytest.raises(ValueError, match="DEEPSEEK_API_KEY, DATABASE_URL"):
        settings.require_runtime_settings()


def test_environment_can_override_initial_model(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_MODEL", "another-supported-model")
    assert Settings(_env_file=None).deepseek_model == "another-supported-model"


def test_secrets_are_excluded_from_representations_and_serialization():
    settings = Settings(
        _env_file=None, deepseek_api_key="unit-test-secret",
        database_url="postgresql://operator:private-password@localhost/demo",
    )
    settings.require_runtime_settings()
    output = repr(settings) + settings.model_dump_json()
    assert "unit-test-secret" not in output
    assert "private-password" not in output
    assert "deepseek_api_key" not in settings.model_dump()
    assert "database_url" not in settings.model_dump()


@pytest.mark.parametrize("overrides", [
    {"context_window_tokens": 1000},
    {"summary_trigger_tokens": 12001},
    {"request_timeout_seconds": 0},
    {"max_request_retries": 6},
    {"memory_result_limit": 21},
    {"history_retention_days": 0},
    {"deepseek_thinking": "unknown"},
    {"deepseek_model": " "},
    {"deepseek_base_url": "https://operator:secret@example.com"},
    {"database_url": "sqlite:///demo.db"},
])
def test_invalid_operating_configuration_is_rejected(overrides):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **overrides)


def test_error_text_does_not_echo_database_secret():
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, database_url="sqlite://operator:private-password@host/db")
    assert "private-password" not in str(error.value)


def test_example_settings_and_offline_bootstrap():
    settings = Settings(_env_file=ROOT / ".env.example", prompt_dir=ROOT / "prompts")
    with patch("socket.create_connection", side_effect=AssertionError("unexpected network")):
        foundation = prepare_foundation(settings)
    assert len(foundation.prompts) == 4
    assert settings.database_url is None
    assert settings.deepseek_api_key is None
    assert "deepseek_api_key" not in foundation.model_configuration.model_dump()
