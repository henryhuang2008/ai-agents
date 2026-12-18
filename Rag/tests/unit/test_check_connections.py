"""Verify the connection-check script without contacting external services."""

import json

import pytest

from graph_rag.config import Settings
from scripts import check_connections


@pytest.mark.parametrize("status", ["passed", "failed"])
def test_script_reports_check_results(tmp_path, monkeypatch, status):
    settings = Settings(_env_file=None, project_root=tmp_path)
    calls = []

    def run_checks(probe_settings, **options):
        calls.append((probe_settings, options))
        return [check_connections.CheckResult("bailian", status)]

    monkeypatch.setattr(check_connections, "Settings", lambda: settings)
    monkeypatch.setattr(check_connections, "run_compatibility_checks", run_checks)
    monkeypatch.setattr(check_connections, "RUN_ELASTICSEARCH", False)
    monkeypatch.setattr(check_connections, "RUN_DEEPSEEK", False)

    if status == "failed":
        with pytest.raises(SystemExit) as exc:
            check_connections.main()
        assert exc.value.code == 1
    else:
        check_connections.main()

    probe_settings, options = calls[0]
    assert options == {"elasticsearch": False, "bailian": True, "deepseek": False}
    assert probe_settings.deepseek_model == (
        settings.deepseek_model or check_connections.DEEPSEEK_PROBE_MODEL
    )
    report_path = settings.resolve_path(settings.state_dir) / "stage-2-compatibility.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["checks"] == [{"name": "bailian", "status": status, "details": {}}]


def test_disabled_checks_are_pending_without_connecting(tmp_path):
    settings = Settings(_env_file=None, project_root=tmp_path)
    results = check_connections.run_compatibility_checks(
        settings, elasticsearch=False, bailian=False, deepseek=False
    )
    assert [(result.name, result.status) for result in results] == [
        ("elasticsearch", "pending"),
        ("bailian", "pending"),
        ("deepseek", "pending"),
    ]
