from decimal import Decimal

import pytest

from cot_research.config import ConfigurationError, load_settings


def test_environment_takes_precedence_and_unused_provider_is_optional(
    tmp_path, monkeypatch
):
    (tmp_path / ".env").write_text(
        "LLM_PROVIDER=deepseek\nDEEPSEEK_API_KEY=local-secret\nLLM_BUDGET_USD=1\nLLM_PAID_CALLS_ENABLED=true\n"
    )
    monkeypatch.setenv("DEEPSEEK_API_KEY", "process-secret")
    settings = load_settings(tmp_path, require_key=True)
    assert settings.api_key == "process-secret"
    assert settings.budget == Decimal(1)
    assert "process-secret" not in repr(settings)
    assert "process-secret" not in str(settings.public())


@pytest.mark.parametrize(
    "setting,value",
    [
        ("LLM_PROVIDER", "unknown"),
        ("LLM_BUDGET_USD", "NaN"),
        ("LLM_BUDGET_USD", "-1"),
        ("LLM_PAID_CALLS_ENABLED", "yes"),
        ("DEEPSEEK_THINKING", "enabled"),
        ("DEEPSEEK_BASE_URL", "https://other.example"),
        ("DEEPSEEK_BASE_URL", "https://secret@api.deepseek.com"),
    ],
)
def test_invalid_settings_are_rejected_without_values(
    tmp_path, monkeypatch, setting, value
):
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv(setting, value)
    with pytest.raises(ConfigurationError):
        load_settings(tmp_path)


def test_openai_requires_only_its_own_configuration(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_MODEL", "configured-model")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-test-secret")
    assert load_settings(tmp_path, True).provider == "openai"


def test_no_key_needed_for_offline_configuration(tmp_path):
    assert not load_settings(tmp_path).api_key
    assert load_settings(tmp_path).provider == "deepseek"
    assert load_settings(tmp_path).model == "deepseek-flash"
    with pytest.raises(ConfigurationError):
        load_settings(tmp_path, True)


def test_experiment_profile_loaded_from_dotenv(tmp_path, config):
    from cot_research.config import experiment_config
    from cot_research.storage import write_json

    (tmp_path / ".env").write_text("EXPERIMENT_CONFIG=config/custom.json\n")
    write_json(tmp_path / "config/custom.json", config)
    assert experiment_config(tmp_path)["experiment_id"] == config["experiment_id"]


def test_experiment_profile_cannot_escape_project(tmp_path, monkeypatch):
    from cot_research.config import experiment_config_path

    monkeypatch.setenv("EXPERIMENT_CONFIG", "../outside.json")
    with pytest.raises(ConfigurationError):
        experiment_config_path(tmp_path)


def test_default_profile_selects_deepseek_staged_workflow(tmp_path, config):
    from cot_research.config import experiment_config
    from cot_research.storage import write_json

    config.update(workflow="staged", experiment_id="default-staged")
    write_json(tmp_path / "config/deepseek-staged.json", config)
    selected = experiment_config(tmp_path)
    assert selected["provider"] == "deepseek"
    assert selected["workflow"] == "staged"
    assert load_settings(tmp_path).model == selected["model"]
