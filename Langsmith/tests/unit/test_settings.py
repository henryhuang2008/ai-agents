import pytest
from pydantic import ValidationError

from support_assistant.config.settings import ConfigurationError, Settings


def test_default_environment_uses_development_project() -> None:
    settings = Settings(_env_file=None)
    assert settings.app_env == "development"
    assert settings.langsmith_project_for_environment == "support-development"


def test_test_environment_routes_to_test_project() -> None:
    settings = Settings(app_env="test", langsmith_project="support-test", _env_file=None)
    assert settings.langsmith_project_for_environment == "support-test"


def test_mismatched_project_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production", langsmith_project="support-test", _env_file=None)


def test_invalid_environment_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="staging", _env_file=None)


def test_deepseek_settings_are_optional_until_generation() -> None:
    settings = Settings(
        deepseek_api_key=None,
        deepseek_model=None,
        _env_file=None,
    )
    with pytest.raises(ConfigurationError, match="DEEPSEEK_API_KEY"):
        settings.require_deepseek()


def test_bailian_settings_are_optional_until_embedding() -> None:
    settings = Settings(
        dashscope_api_key=None,
        bailian_base_url=None,
        bailian_embedding_model=None,
        _env_file=None,
    )
    with pytest.raises(ConfigurationError, match="DASHSCOPE_API_KEY"):
        settings.require_bailian()
