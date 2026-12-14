import importlib.util
import json
from pathlib import Path

import pytest
from conftest import research_responses

from plan_and_execute.agent.runner import run_research
from plan_and_execute.config import ConfigurationError
from plan_and_execute.models import ResearchRequest
from plan_and_execute.reporting import write_artifacts

ROOT = Path(__file__).resolve().parents[1]


def startup():
    spec = importlib.util.spec_from_file_location("research_startup", ROOT / "main.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_import_is_safe(capsys):
    startup()
    assert capsys.readouterr().out == ""


def test_main_runs_and_writes_artifacts(settings, sources, scripted, monkeypatch, tmp_path, capsys):
    module = startup()
    roles, _ = scripted(research_responses())
    monkeypatch.setattr(module, "load_settings", lambda path: settings)
    monkeypatch.setattr(module, "build_role_models", lambda settings: roles)
    monkeypatch.setattr(module, "FixtureSources", lambda: sources)
    monkeypatch.setattr(module, "PROJECT_ROOT", tmp_path)
    assert module.main() == 0
    report = next((tmp_path / "outputs").glob("*/manifest.json"))
    manifest = json.loads(report.read_text())
    assert manifest["brief"]["status"] == "complete"
    assert manifest["sources"] and manifest["evidence"]
    assert "test-secret-never-log" not in report.read_text()
    assert "test-secret-never-log" not in capsys.readouterr().out


def test_bad_configuration_makes_no_model(settings, monkeypatch, capsys):
    module = startup()

    def fail(path):
        raise ConfigurationError("Invalid configuration: provider roles")

    monkeypatch.setattr(module, "load_settings", fail)
    monkeypatch.setattr(
        module, "build_role_models", lambda settings: pytest.fail("Must not create a model")
    )
    assert module.main() == 2
    assert "Configure" in capsys.readouterr().err


def test_artifacts_preserve_partial_run_and_synthetic_notice(settings, sources, scripted, tmp_path):
    roles, _ = scripted([{"clarification": "Which audience?"}])
    state, budget = run_research(ResearchRequest(goal="Research"), roles, sources, settings)
    directory = write_artifacts(state, budget, roles, sources.description(), tmp_path)
    assert {file.name for file in directory.iterdir()} == {
        "brief.md",
        "manifest.json",
        "events.jsonl",
    }
    assert "Synthetic frozen" in (directory / "brief.md").read_text(encoding="utf-8")
    assert (
        json.loads((directory / "manifest.json").read_text())["brief"]["status"] == "clarification"
    )
