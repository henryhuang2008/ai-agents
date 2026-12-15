"""Local configuration checks: no provider credentials or network required."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from graph_rag.config import (
    ConfigurationError,
    IngestionOptions,
    QueryFilters,
    RetrievalOptions,
    Settings,
    SourceRule,
)
from graph_rag.models import FileType, IngestionMode, RetrievalMode


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)


def settings(**overrides):
    return Settings(_env_file=None, **overrides)


def test_standard_ingestion_does_not_require_deepseek():
    config = settings(dashscope_api_key="test-embedding-key")
    config.validate_for_ingestion([IngestionMode.RAG_ONLY])
    assert config.deepseek_api_key is None
    assert config.ingestion.default_mode is IngestionMode.RAG_ONLY
    assert config.retrieval.mode is RetrievalMode.COMBINED


def test_graph_ingestion_requires_deepseek_without_printing_secret():
    config = settings(dashscope_api_key="private-bailian-value")
    with pytest.raises(ConfigurationError) as error:
        config.validate_for_ingestion(["rag_only", "graph_rag"])
    assert "DEEPSEEK_API_KEY" in str(error.value)
    assert "DEEPSEEK_MODEL" in str(error.value)
    assert "private-bailian-value" not in str(error.value)


@pytest.mark.parametrize("mode", list(RetrievalMode))
def test_answers_need_both_providers_in_every_mode(mode):
    config = settings(retrieval=RetrievalOptions(mode=mode))
    with pytest.raises(ConfigurationError) as error:
        config.validate_for_question()
    assert "DASHSCOPE_API_KEY" in str(error.value)
    assert "DEEPSEEK_API_KEY" in str(error.value)


def test_valid_provider_settings_are_kept_separate_and_redacted():
    config = settings(
        dashscope_api_key="private-bailian-value",
        deepseek_api_key="private-deepseek-value",
        deepseek_model="configured-model",
    )
    config.validate_for_ingestion(["graph_rag"])
    config.validate_for_question()
    assert config.dashscope_api_key.get_secret_value() != (
        config.deepseek_api_key.get_secret_value()
    )
    for secret in ("private-bailian-value", "private-deepseek-value"):
        assert secret not in repr(config)
        assert secret not in config.model_dump_json()


def test_environment_overrides_env_file_and_blanks_are_optional(tmp_path, monkeypatch):
    environment_file = tmp_path / ".env"
    environment_file.write_text(
        "DASHSCOPE_API_KEY=file-value\nDEEPSEEK_API_KEY=\nDEEPSEEK_MODEL=\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DASHSCOPE_API_KEY", "process-value")
    config = Settings(_env_file=environment_file)
    assert config.dashscope_api_key.get_secret_value() == "process-value"
    assert config.deepseek_api_key is None
    assert config.deepseek_model is None


def test_source_override_then_category_then_default_independent_of_format():
    options = IngestionOptions(
        category_modes={"manual": IngestionMode.GRAPH_RAG},
        source_rules=(
            SourceRule(source_path="safety.pdf", document_type="policy"),
            SourceRule(source_path="manual.pdf", document_type="manual"),
            SourceRule(
                source_path="ordinary.docx",
                document_type="manual",
                ingestion_mode=IngestionMode.RAG_ONLY,
            ),
        ),
    )
    assert options.policy_for("manual.pdf") == ("manual", IngestionMode.GRAPH_RAG)
    assert options.policy_for("ordinary.docx") == ("manual", IngestionMode.RAG_ONLY)
    assert options.policy_for("safety.pdf") == ("policy", IngestionMode.RAG_ONLY)
    assert options.policy_for("unknown.pdf") == ("general", IngestionMode.RAG_ONLY)


def test_windows_source_keys_are_normalized_and_ambiguous_rules_rejected():
    options = IngestionOptions(
        source_rules=(SourceRule(source_path="manuals\\pump.pdf", document_type="manual"),)
    )
    assert options.policy_for("MANUALS/pump.pdf")[0] == "manual"
    with pytest.raises(ValidationError, match="more than once"):
        IngestionOptions(
            source_rules=(
                SourceRule(source_path="pump.pdf"),
                SourceRule(source_path="PUMP.pdf"),
            )
        )


@pytest.mark.parametrize("source", ["../private.pdf", "C:\\private.pdf", "/private.pdf", ""])
def test_source_rules_require_relative_paths(source):
    with pytest.raises(ValidationError, match="relative path"):
        SourceRule(source_path=source)


@pytest.mark.parametrize("field", ["embedding_dimensions", "embedding_batch_size"])
def test_embedding_numeric_settings_must_be_positive(field):
    with pytest.raises(ValidationError):
        settings(**{field: 0})


def test_unknown_modes_and_categories_are_rejected():
    with pytest.raises(ValidationError):
        IngestionOptions(default_mode="automatic")
    with pytest.raises(ValidationError):
        RetrievalOptions(mode="automatic")
    with pytest.raises(ValidationError):
        SourceRule(source_path="file.pdf", document_type="Manual or Policy")


def test_graph_hops_and_filter_vocabulary():
    with pytest.raises(ValidationError):
        RetrievalOptions(graph_hops=3)
    filters = QueryFilters(file_types=["pdf"], ingestion_modes=["rag_only"])
    assert filters.file_types == (FileType.PDF,)
    assert filters.ingestion_modes == (IngestionMode.RAG_ONLY,)


def test_paths_resolve_from_project_not_working_directory(tmp_path, monkeypatch):
    config = settings(project_root=tmp_path)
    monkeypatch.chdir(tmp_path.parent)
    assert config.resolve_path(config.documents_dir) == tmp_path / "data" / "documents"
    assert config.resolve_path(Path("data/state")) == tmp_path / "data" / "state"


def test_elasticsearch_auth_requires_one_complete_method():
    with pytest.raises(ValidationError, match="supplied together"):
        settings(elasticsearch_username="user")
    with pytest.raises(ValidationError, match="not both"):
        settings(
            elasticsearch_api_key="private-key",
            elasticsearch_username="user",
            elasticsearch_password="private-password",
        )
    settings(elasticsearch_username="user", elasticsearch_password="private-password")


def test_validation_errors_do_not_echo_bad_secret_values():
    with pytest.raises(ValidationError) as error:
        settings(
            elasticsearch_api_key="private-key",
            elasticsearch_username="user",
            elasticsearch_password="private-password",
        )
    assert "private-key" not in str(error.value)
    assert "private-password" not in str(error.value)


def test_example_environment_can_be_loaded_without_keys():
    example = Path(__file__).resolve().parents[2] / ".env.example"
    config = Settings(_env_file=example)
    assert config.deepseek_model == "deepseek-flash"
    assert config.dashscope_api_key is None
    with pytest.raises(ConfigurationError, match="DASHSCOPE_API_KEY"):
        config.validate_for_ingestion(["rag_only"])


def test_no_empty_or_invalid_ingestion_selection():
    with pytest.raises(ConfigurationError, match="at least one"):
        settings().validate_for_ingestion([])
    with pytest.raises(ValueError):
        settings().validate_for_ingestion(["unknown"])
