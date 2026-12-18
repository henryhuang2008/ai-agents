from cot_patterns.infrastructure.deepseek import MissingAPIKeyError, load_model_settings, require_api_key


def test_environment_values_override_dotenv(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "DEEPSEEK_API_KEY=file-key\nDEEPSEEK_MODEL=file-model\n", encoding="utf-8"
    )
    monkeypatch.setenv("DEEPSEEK_API_KEY", "environment-key")
    monkeypatch.setenv("DEEPSEEK_MODEL", "environment-model")
    assert load_model_settings(tmp_path) == ("environment-key", "environment-model")


def test_empty_environment_key_does_not_fall_back_to_dotenv(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("DEEPSEEK_API_KEY=file-key\n", encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    assert load_model_settings(tmp_path)[0] == ""
    try:
        require_api_key(tmp_path)
    except MissingAPIKeyError as exc:
        assert "DEEPSEEK_API_KEY is missing" in str(exc)
    else:
        raise AssertionError("an empty process key must not use a .env key")
