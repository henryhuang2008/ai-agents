from pathlib import Path

import pytest
from pydantic import ValidationError

from plan_and_execute.config import ConfigurationError, Settings, load_settings


def test_defaults_and_blank_role_values(settings):
    assert settings.llm_default_route == "deepseek"
    assert settings.resolve("executor")[:2] == ("deepseek", "deepseek-chat")
    values = settings.model_dump()
    values.update(llm_executor_route="", llm_executor_model="")
    assert Settings(_env_file=None, **values).resolve("executor")[:2] == (
        "deepseek",
        "deepseek-chat",
    )


def test_role_models_can_differ_on_same_provider(settings):
    values = settings.model_dump()
    values.update(llm_planner_model="reasoner", llm_executor_model="fast-model")
    split = Settings(_env_file=None, **values)
    assert split.resolve("planner")[:2] == ("deepseek", "reasoner")
    assert split.resolve("executor")[:2] == ("deepseek", "fast-model")


def test_cross_provider_override_and_unused_key(settings):
    values = settings.model_dump()
    values.update(
        llm_executor_route="openai",
        llm_openai_model="selected-model",
        openai_api_key="other-secret",
    )
    assert Settings(_env_file=None, **values).resolve("executor")[:2] == (
        "openai",
        "selected-model",
    )
    assert settings.openai_api_key is None


@pytest.mark.parametrize(
    "change",
    [
        {"llm_default_route": "unknown"},
        {"deepseek_api_key": " "},
        {"llm_executor_route": "openai"},
        {"llm_planner_model": " ", "llm_deepseek_model": " "},
        {"agent_max_tasks": 0},
        {"agent_max_actions_per_task": 0},
        {"agent_max_tool_calls": 0},
        {"agent_max_model_calls": 1},
        {"agent_max_plan_revisions": -1},
        {"agent_max_runtime_seconds": float("inf")},
        {"llm_request_timeout_seconds": 0},
        {"research_source_mode": "unknown"},
    ],
)
def test_invalid_settings_are_sanitized(settings, change):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **{**settings.model_dump(), **change})
    assert "test-secret-never-log" not in str(error.value)


def test_dotenv_environment_precedence(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text("DEEPSEEK_API_KEY=test-secret\nLLM_EXECUTOR_MODEL=dotenv-model\n")
    monkeypatch.setenv("LLM_EXECUTOR_MODEL", "environment-model")
    assert load_settings(path).resolve("executor")[1] == "environment-model"


def test_configuration_error_contains_only_field_names(monkeypatch):
    monkeypatch.setenv("LLM_DEFAULT_ROUTE", "sensitive-input")
    with pytest.raises(ConfigurationError) as error:
        load_settings(None)
    assert "sensitive-input" not in str(error.value)


def test_env_template_has_all_supported_role_fields():
    text = (Path(__file__).resolve().parents[1] / ".env.example").read_text()
    assert "LLM_DEFAULT_ROUTE=deepseek" in text
    for role in ("PLANNER", "EXECUTOR", "REVIEWER", "WRITER"):
        assert f"LLM_{role}_MODEL=" in text
        assert f"LLM_{role}_ROUTE=" in text
