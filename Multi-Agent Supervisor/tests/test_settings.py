import pytest
from pydantic import SecretStr, ValidationError

from multi_agent_supervisor.llm import MissingCredentialsError, create_chat_model
from multi_agent_supervisor.settings import Settings


def test_offline_settings_use_safe_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("MODEL_ALIAS", raising=False)
    settings = Settings(_env_file=None)
    assert settings.deepseek_api_key is None
    assert settings.model_alias == "deepseek-chat"


def test_invalid_timeout_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(request_timeout=0, _env_file=None)


def test_model_factory_reports_missing_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(MissingCredentialsError, match="DEEPSEEK_API_KEY"):
        create_chat_model(Settings(_env_file=None))


def test_model_factory_constructs_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        deepseek_api_key=SecretStr("local-test-key"),
        _env_file=None,
    )
    model = create_chat_model(settings)
    assert model.model == settings.model_alias
