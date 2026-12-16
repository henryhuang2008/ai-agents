import pytest

from agent_app.config import ConfigurationError, load_settings


def test_loads_configured_settings_without_revealing_api_key():
    settings = load_settings(
        {
            "DEEPSEEK_API_KEY": "test-key-not-for-display",
            "HTTP_CONNECT_TIMEOUT_SECONDS": "2.5",
            "HTTP_MAX_ATTEMPTS": "4",
        }
    )

    assert settings.deepseek_model == "deepseek-chat"
    assert settings.http_connect_timeout_seconds == 2.5
    assert settings.http_max_attempts == 4
    assert "test-key-not-for-display" not in repr(settings)


def test_missing_api_key_has_actionable_error():
    with pytest.raises(ConfigurationError, match="DEEPSEEK_API_KEY is required"):
        load_settings({})


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "invalid"])
def test_rejects_invalid_timeout(value):
    with pytest.raises(ConfigurationError):
        load_settings(
            {
                "DEEPSEEK_API_KEY": "test-key",
                "HTTP_READ_TIMEOUT_SECONDS": value,
            }
        )


def test_loads_optional_dotenv_file_without_overriding_environment(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "DEEPSEEK_API_KEY=file-key\nDEEPSEEK_MODEL=file-model\n",
        encoding="utf-8",
    )

    settings = load_settings(dotenv_path=dotenv)

    assert settings.deepseek_api_key == "file-key"
    assert settings.deepseek_model == "file-model"
