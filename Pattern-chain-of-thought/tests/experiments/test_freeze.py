import pytest

from cot_research.config import ConfigurationError
from cot_research.experiments.freeze import freeze, verify_freeze
from cot_research.models import Question
from cot_research.storage import write_json


def test_freeze_detects_modified_prompts_and_retains_original(
    tmp_path, config, monkeypatch
):
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("EXPERIMENT_CONFIG", "config/experiment.json")
    config["companies"] = [{"ticker": "TEST", "cik": 1, "split": "development"}]
    write_json(tmp_path / "config/experiment.json", config)
    (tmp_path / "pyproject.toml").write_text("# test package")
    source = tmp_path / "src/cot_research/experiments/prompts.py"
    source.parent.mkdir(parents=True)
    source.write_text("PROMPT = 'initial'")
    records = [
        Question(
            id=f"TEST-{family}",
            ticker="TEST",
            split="development",
            family=family,
            prompt="Question",
            expected={},
            tolerance="0.01",
            period="2025-12-31",
            required_evidence=["TEST-CF"],
        ).model_dump(mode="json")
        for family in [
            "extraction",
            "reconciliation",
            "attribution",
            "interpretation",
            "sufficiency",
        ]
    ]
    write_json(tmp_path / "data/benchmark/questions.json", records)
    original = freeze(tmp_path)
    assert verify_freeze(tmp_path) == original
    source.write_text("PROMPT = 'changed'")
    with pytest.raises(ConfigurationError, match="changed"):
        verify_freeze(tmp_path)
    with pytest.raises(ConfigurationError, match="existing freeze differs"):
        freeze(tmp_path)


def test_profile_freezes_are_isolated(tmp_path, config, monkeypatch):
    from cot_research.storage import read_json

    config["companies"] = [{"ticker": "TEST", "cik": 1, "split": "development"}]
    write_json(tmp_path / "config/experiment.json", config)
    openai = {
        **config,
        "experiment_id": "openai-test",
        "provider": "openai",
        "model": "compatible-model",
        "thinking": "disabled",
        "pricing_provider": "openai",
        "pricing_model": "compatible-model",
    }
    write_json(tmp_path / "config/openai-experiment.json", openai)
    (tmp_path / "pyproject.toml").write_text("# test package")
    records = [
        Question(
            id=f"TEST-{family}",
            ticker="TEST",
            split="development",
            family=family,
            prompt="Question",
            expected={},
            tolerance="0.01",
            period="2025-12-31",
            required_evidence=["TEST-CF"],
        ).model_dump(mode="json")
        for family in [
            "extraction",
            "reconciliation",
            "attribution",
            "interpretation",
            "sufficiency",
        ]
    ]
    write_json(tmp_path / "data/benchmark/questions.json", records)
    monkeypatch.setenv("EXPERIMENT_CONFIG", "config/experiment.json")
    deepseek = freeze(tmp_path)
    monkeypatch.setenv("EXPERIMENT_CONFIG", "config/openai-experiment.json")
    openai_state = freeze(tmp_path)
    assert (
        read_json(tmp_path / "results" / config["experiment_id"] / "freeze.json")
        == deepseek
    )
    assert verify_freeze(tmp_path) == openai_state
    monkeypatch.setenv("EXPERIMENT_CONFIG", "config/experiment.json")
    assert verify_freeze(tmp_path) == deepseek
