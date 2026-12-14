import importlib.util
from pathlib import Path


def test_offline_evaluation_keeps_scripted_results_distinct(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts" / "evaluate.py"
    spec = importlib.util.spec_from_file_location("research_evaluation", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    (tmp_path / "docs").mkdir()
    monkeypatch.setattr(module, "ROOT", tmp_path)
    report = module.evaluate_offline()
    assert report["mode"] == "offline-scripted"
    assert len(report["checks"]) == 10
    assert all(check["status"] == "complete" for check in report["checks"])
    controlled = next(
        check for check in report["checks"] if check["case"] == "controlled-scripted-replanning"
    )
    assert controlled["counts"]["revisions"] == 1
    assert controlled["revisions"][0]["superseded_task_ids"] == ["read-1", "synthesize"]
    assert all(check["monetary_cost"] is None for check in report["checks"])


def test_live_role_comparison_is_pending_without_a_distinct_model(settings, sources):
    path = Path(__file__).resolve().parents[1] / "scripts" / "evaluate.py"
    spec = importlib.util.spec_from_file_location("role_comparison", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.compare_role_models(settings, sources)
    assert result["status"] == "pending" and result["checks"] == []
