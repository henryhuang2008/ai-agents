from pathlib import Path

import pytest

from hitl.features.approvals.service import ApprovalService, ProposalMismatch
from hitl.features.scripts.checkpoints.runner import ScriptCheckpointRunner
from hitl.features.scripts.launch.runner import ScriptInvocation, ScriptLaunchRunner
from hitl.shared.persistence.database import Database


def test_prelaunch_script_requires_matching_approval(tmp_path: Path) -> None:
    script = tmp_path / "demo.py"
    script.write_text("print('ran')", encoding="utf-8")
    database = Database(f"sqlite:///{tmp_path / 'app.sqlite3'}")
    service = ApprovalService(database)
    runner = ScriptLaunchRunner(service)
    invocation = ScriptInvocation.from_file("demo", script, ("ORDER-123",))
    registered = runner.register(invocation)
    assert runner.run(registered["workflow"]["id"], invocation)["status"] == "waiting_for_approval"
    service.decide(registered["approval"]["id"], "approved", "reviewer")
    assert runner.run(registered["workflow"]["id"], invocation)["status"] == "completed"
    changed = ScriptInvocation.from_file("demo", script, ("ORDER-999",))
    with pytest.raises(ProposalMismatch):
        runner.run(registered["workflow"]["id"], changed)


def test_checkpoint_script_pauses_twice_and_survives_runner_restart(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'script.sqlite3'}"
    database = Database(database_url)
    service = ApprovalService(database)
    runner = ScriptCheckpointRunner(database, service)
    first = runner.start("ORDER-123")
    assert first["status"] == "waiting_for_approval"
    first_approval = first["approval"]
    service.decide(first_approval["id"], "approved", "reviewer")
    second = runner.resume(first["workflow_id"] if "workflow_id" in first else service.get_approval(first_approval["id"])["workflow_id"])
    assert second["status"] == "waiting_for_approval"
    assert second["approval"]["checkpoint"] == "response_review"
    restarted = ScriptCheckpointRunner(Database(database_url), ApprovalService(Database(database_url)))
    service.decide(second["approval"]["id"], "approved", "reviewer")
    result = restarted.resume(service.get_approval(second["approval"]["id"])["workflow_id"])
    assert result["status"] == "completed"
    assert result["outputs"]["order"]["order_id"] == "ORDER-123"
