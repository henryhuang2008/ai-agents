from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from react_support.config import PROJECT_ROOT, ConfigurationError, Settings, load_settings


def test_defaults_parse_without_credentials(settings_factory: Callable[..., Settings]) -> None:
    settings = settings_factory()
    assert settings.llm_provider == "deepseek"
    assert settings.deepseek_model == "deepseek-flash"
    assert settings.deepseek_base_url == "https://api.deepseek.com"
    with pytest.raises(ConfigurationError, match="DEEPSEEK_API_KEY"):
        settings.validate_for_chat()


def test_dotenv_and_environment_precedence_from_other_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / ".env").write_text(
        "LLM_PROVIDER=openai\nOPENAI_MODEL=file-model\nOPENAI_API_KEY=file-key\nTRACE_ENABLED=true\n"
        "POLICY_SOURCE_DIR=custom/policies\nUNRELATED_SETTING=ignored\n",
        encoding="utf-8",
    )
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    monkeypatch.setenv("OPENAI_MODEL", "environment-model")
    settings = load_settings(project_root=root)
    assert settings.openai_model == "environment-model"
    assert settings.openai_api_key.get_secret_value() == "file-key"
    assert settings.trace_enabled is True
    assert settings.policy_source_dir == root / "custom/policies"
    assert settings.state_db_path == root / ".local/state.sqlite3"
    settings.validate_for_chat()


def test_default_project_paths_do_not_follow_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    settings = Settings(_env_file=None)
    assert settings.policy_source_dir == PROJECT_ROOT / "data/policies"
    assert not tmp_path.joinpath("data").exists()


def test_explicit_settings_override_environment(
    settings_factory: Callable[..., Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_MODEL", "environment-model")
    assert settings_factory(openai_model="explicit-model").openai_model == "explicit-model"


@pytest.mark.parametrize(
    "field",
    [
        "deepseek_api_key",
        "deepseek_model",
        "deepseek_base_url",
        "openai_api_key",
        "openai_model",
        "openai_base_url",
    ],
)
def test_optional_blank_settings_become_none(
    field: str, settings_factory: Callable[..., Settings]
) -> None:
    assert getattr(settings_factory(**{field: " \t "}), field) is None


def test_blank_environment_overrides_dotenv_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env").write_text("OPENAI_API_KEY=file-key\n", encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", " ")
    assert load_settings(tmp_path).openai_api_key is None


def test_selected_chat_does_not_require_other_provider_settings(
    settings_factory: Callable[..., Settings],
) -> None:
    settings_factory(deepseek_api_key="demo-key").validate_for_chat()
    settings_factory(
        llm_provider="openai", openai_api_key="demo-key", openai_model="demo-model"
    ).validate_for_chat()


def test_unused_endpoint_is_not_required_or_validated(
    settings_factory: Callable[..., Settings],
) -> None:
    settings_factory(
        llm_provider="deepseek",
        deepseek_api_key="demo-key",
        deepseek_model="demo-model",
        openai_base_url="not-a-url",
    ).validate_for_chat()


def test_secrets_are_excluded_from_repr_and_serialization(
    settings_factory: Callable[..., Settings],
) -> None:
    settings = settings_factory(
        llm_provider="openai",
        deepseek_api_key="deepseek-demo-secret",
        openai_api_key="openai-demo-secret",
    )
    for output in (
        repr(settings),
        str(settings),
        str(settings.model_dump()),
        settings.model_dump_json(),
    ):
        for secret in ("deepseek-demo-secret", "openai-demo-secret"):
            assert secret not in output
    with pytest.raises(ConfigurationError, match="OPENAI_MODEL") as error:
        settings.validate_for_chat()
    assert "openai-demo-secret" not in str(error.value)


@pytest.mark.parametrize(
    "overrides",
    [
        {"llm_provider": "unknown"},
        {"llm_timeout_seconds": 0},
        {"llm_timeout_seconds": float("nan")},
        {"llm_timeout_seconds": float("inf")},
        {"llm_max_retries": -1},
        {"max_agent_steps": 0},
        {"business_timezone": "Not/AZone"},
    ],
)
def test_invalid_general_settings_are_rejected(
    overrides: dict[str, object], settings_factory: Callable[..., Settings]
) -> None:
    with pytest.raises(ValidationError):
        settings_factory(**overrides)


def test_validation_messages_hide_raw_input(settings_factory: Callable[..., Settings]) -> None:
    with pytest.raises(ValidationError) as error:
        settings_factory(openai_api_key={"value": "private-demo-secret"})
    assert "private-demo-secret" not in str(error.value)


def test_zero_retry_budget_is_valid(settings_factory: Callable[..., Settings]) -> None:
    assert settings_factory(llm_max_retries=0).llm_max_retries == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"policy_chunk_size": 7},
        {"policy_chunk_size": 2001},
        {"policy_chunk_overlap": -1},
        {"policy_chunk_size": 100, "policy_chunk_overlap": 100},
        {"policy_candidate_count": 0},
        {"policy_max_excerpts": 0},
        {"policy_max_evidence_chars": 0},
    ],
)
def test_invalid_policy_retrieval_settings_are_rejected(
    overrides: dict[str, object], settings_factory: Callable[..., Settings]
) -> None:
    with pytest.raises(ValidationError):
        settings_factory(**overrides)


@pytest.mark.parametrize("value", [0, -1])
def test_proposal_lifetime_must_be_positive(settings_factory, value):
    with pytest.raises(ValidationError):
        settings_factory(proposal_ttl_seconds=value)
