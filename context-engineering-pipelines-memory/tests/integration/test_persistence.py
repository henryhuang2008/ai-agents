"""Real PostgreSQL recovery tests, explicitly enabled with TEST_DATABASE_URL."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

pytest.importorskip("psycopg")
pytest.importorskip("langgraph.checkpoint.postgres")

from context_engineering.bootstrap import prepare_foundation
from context_engineering.config import Settings
from context_engineering.contracts import InvestigationInput, TaskIdentity, new_id
from context_engineering.graph.nodes import InvestigationNodes
from context_engineering.investigation.service import load_scenario, run_incident_service
from context_engineering.history.models import HistoryEvent
from context_engineering.storage.artifacts import ArtifactIntegrityError
from context_engineering.storage.operations import OperationUncertain
from context_engineering.storage.postgres import PersistenceConflict
from context_engineering.storage.runtime import manifest_for, open_persistent_runtime
from context_engineering.tools.diagnostics import Diagnostics
from tests.fixtures.chat import FixtureModel

pytestmark = pytest.mark.postgres
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def settings(tmp_path):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("set TEST_DATABASE_URL to an isolated PostgreSQL database")
    return Settings(
        _env_file=None, database_url=url, prompt_dir=ROOT / "prompts",
        migration_dir=ROOT / "migrations", artifact_dir=tmp_path / "artifacts",
        prompt_manifest_dir=tmp_path / "manifests", prompt_release_dir=tmp_path / "bundles",
    )


def request():
    return InvestigationInput(
        mode="start", request_id=new_id("req"), request="Investigate checkout timeouts",
        identity=TaskIdentity(owner_id=new_id("test"), project_id="stage3", thread_id="conversation", task_id="first"),
    )


def resume(original):
    return InvestigationInput(identity=original.identity, mode="resume")


def service():
    return run_incident_service(load_scenario("leaky"))


class CountingDiagnostics(Diagnostics):
    def __init__(self, url):
        super().__init__(url)
        self.executions = 0

    def execute(self, name, arguments):
        self.executions += 1
        return super().execute(name, arguments)


def test_pause_and_fresh_connection_resume_without_duplicate_history_or_tools(settings):
    original = request()
    with service() as server:
        tools = CountingDiagnostics(server.base_url)
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            paused = runtime.run(original, tools, pause_after_diagnostics=True)
            assert paused["status"] == "waiting" and tools.executions == 3
            refs = list(paused["artifacts"])
        model = FixtureModel("leaky")
        with open_persistent_runtime(settings, adapter=model) as runtime:
            result = runtime.run(resume(original), tools)
            assert result["status"] == "completed" and tools.executions == 3
            events = runtime.persistence.history.list_thread(original.identity)
            assert sum(event.kind == "user" for event in events) == 1
            assert [event.sequence for event in events] == list(range(1, len(events) + 1))
            assert len({event.event_id for event in events}) == len(events)
            assert result["artifacts"] == refs
            for reference in refs:
                assert isinstance(runtime.persistence.artifacts.read(original.identity, reference.artifact_id), dict)
            assert [call.purpose for call in model.calls] == ["investigation", "report", "extraction"]


def test_history_and_completed_operations_ahead_of_checkpoint_are_reconciled(settings, monkeypatch):
    original = request()
    run_tools = InvestigationNodes.tools

    def crash_after_tools(nodes, state):
        # Execute the real tool node and stop before its state update reaches the checkpointer.
        run_tools(nodes, state)
        raise RuntimeError("simulated failure after durable results, before graph checkpoint")

    with service() as server:
        tools = CountingDiagnostics(server.base_url)
        with monkeypatch.context() as patch:
            patch.setattr(InvestigationNodes, "tools", crash_after_tools)
            with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
                with pytest.raises(RuntimeError, match="simulated failure"):
                    runtime.run(original, tools)
                assert tools.executions == 3
                saved = runtime.persistence.history.list_thread(original.identity)
                assert len(saved) == 8
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            result = runtime.run(resume(original), tools)
            assert result["status"] == "completed" and tools.executions == 3
            events = runtime.persistence.history.list_thread(original.identity)
            assert [event.event_id for event in events[:8]] == [event.event_id for event in saved]
            assert len({event.event_id for event in events}) == len(events)


def test_new_task_keeps_conversation_but_resets_task_state(settings):
    first = request()
    second = InvestigationInput(
        identity=first.identity.model_copy(update={"task_id": "second"}),
        mode="start", request_id=new_id("req"), request="Investigate again with fresh diagnostics",
    )
    with service() as server:
        tools = CountingDiagnostics(server.base_url)
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            old = runtime.run(first, tools)
        model = FixtureModel("leaky")
        with open_persistent_runtime(settings, adapter=model) as runtime:
            result = runtime.run(second, tools)
            assert tools.executions == 6 and result["identity"] == second.identity
            assert result["tool_rounds"] == 2
            assert not ({ref.source_id for ref in old["evidence"]} & {ref.source_id for ref in result["evidence"]})
            assert all(event.identity.task_id == "second" for event in result["events"])
            history = runtime.persistence.history.list_thread(second.identity)
            assert sum(event.kind == "user" for event in history) == 2
            assert history[-1].sequence == len(history)
            assert len(model.seen_messages[0]) > 2  # Same-conversation continuity retained.


def test_completed_start_retry_does_not_execute_again(settings):
    original = request()
    with service() as server:
        tools = CountingDiagnostics(server.base_url)
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            runtime.run(original, tools)
        model = FixtureModel("leaky")
        with open_persistent_runtime(settings, adapter=model) as runtime:
            result = runtime.run(original, tools)
            assert result["status"] == "completed" and tools.executions == 3 and not model.calls


def test_resume_uses_saved_prompts_and_model_not_current_defaults(settings):
    original = request()
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            paused = runtime.run(original, Diagnostics(server.base_url), pause_after_diagnostics=True)
        changed = settings.model_copy(update={"prompt_dir": settings.artifact_dir / "missing", "deepseek_model": "other-model"})
        with open_persistent_runtime(changed, adapter=FixtureModel("leaky")) as runtime:
            result = runtime.run(resume(original), Diagnostics(server.base_url))
            assert result["prompt_references"] == paused["prompt_references"]
            assert runtime.foundation.model_configuration.model == settings.deepseek_model


def test_unknown_scope_and_incompatible_workflow_are_rejected(settings):
    original = request()
    model = FixtureModel("leaky")
    with open_persistent_runtime(settings, adapter=model) as runtime:
        with pytest.raises(PersistenceConflict, match="no saved task"):
            runtime.run(resume(original), Diagnostics("http://127.0.0.1:1"))
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            runtime.run(original, Diagnostics(server.base_url), pause_after_diagnostics=True)
            runtime.persistence.database.connection.execute(
                "UPDATE context_memory.tasks SET manifest=jsonb_set(manifest,'{workflow_version}','\"incompatible\"') WHERE owner_id=%s",
                (original.identity.owner_id,),
            )
        with open_persistent_runtime(settings, adapter=model) as runtime:
            with pytest.raises(PersistenceConflict, match="workflow version"):
                runtime.run(resume(original), Diagnostics(server.base_url))
    assert not model.calls


def test_artifact_integrity_and_scope_are_checked_before_resume(settings):
    original = request()
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            paused = runtime.run(original, Diagnostics(server.base_url), pause_after_diagnostics=True)
            reference = paused["artifacts"][0]
            other = original.identity.model_copy(update={"owner_id": "someone_else"})
            with pytest.raises(ArtifactIntegrityError):
                runtime.persistence.artifacts.read(other, reference.artifact_id)
            with pytest.raises(ArtifactIntegrityError):
                runtime.persistence.artifacts._path("../../outside")
            (settings.artifact_dir / reference.relative_path).write_text("corrupted")
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            with pytest.raises(ArtifactIntegrityError, match="integrity"):
                runtime.run(resume(original), Diagnostics(server.base_url))


def test_history_only_start_can_resume_without_an_initial_checkpoint(settings):
    original = request()
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        manifest = manifest_for(prepare_foundation(settings), "fixture", "checkout_demo")
        manifest["constraints"] = ["Read-only"]
        runtime.persistence.database.create_task(original, manifest)
        runtime.persistence.history.record(HistoryEvent(
            event_id=original.request_id, identity=original.identity, run_id=original.run_id,
            sequence=1, kind="user", content=original.request,
        ))
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            assert runtime.run(resume(original), Diagnostics(server.base_url))["status"] == "completed"
            assert sum(event.kind == "user" for event in runtime.persistence.history.list_thread(original.identity)) == 1


def test_thread_lock_prevents_concurrent_execution(settings):
    original = request()
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as one:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as two:
            with one.persistence.database.lock_thread(original.identity):
                with pytest.raises(PersistenceConflict, match="another execution"):
                    two.run(original, Diagnostics("http://127.0.0.1:1"))


def test_uncertain_external_action_reconciles_without_duplicate_execution(settings):
    original = request()
    external = {}
    class SimulatedCrash(BaseException):
        pass
    def perform(operation_id):
        external[operation_id] = {"applied": True}
        raise SimulatedCrash()
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        manifest = manifest_for(prepare_foundation(settings), "fixture", "checkout_demo")
        manifest["constraints"] = []
        runtime.persistence.database.create_task(original, manifest)
        journal = runtime.persistence.operations
        args = (original.identity, original.run_id, "controlled_call", "synthetic_external_action", {}, "test_double")
        with pytest.raises(SimulatedCrash):
            journal.execute(*args, perform)
        with pytest.raises(OperationUncertain):
            journal.execute(*args, lambda _: pytest.fail("must not blindly repeat"))
        outcome = journal.execute(*args, lambda _: pytest.fail("already applied"), reconcile=external.get)
        assert outcome.observation["data"] == {"applied": True} and len(external) == 1
        cached = journal.execute(*args, lambda _: pytest.fail("completed result must be cached"))
        assert cached.observation == outcome.observation


def test_large_result_is_referenced_in_checkpoint_context(settings):
    original = request()
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        manifest = manifest_for(prepare_foundation(settings), "fixture", "checkout_demo")
        manifest["constraints"] = []
        runtime.persistence.database.create_task(original, manifest)
        raw = {"log": "x" * 20000}
        outcome = runtime.persistence.operations.execute(
            original.identity, original.run_id, "large_call", "synthetic_log", {}, "test_double", lambda _: raw, read_only=True,
        )
        assert outcome.observation["data"]["truncated"]
        assert len(json.dumps(outcome.observation)) < 6000
        assert runtime.persistence.artifacts.read(original.identity, outcome.artifact.artifact_id) == raw


def test_checkpoint_can_be_resumed_in_a_separate_python_process(settings, tmp_path):
    original = request()
    payload = tmp_path / "input.json"
    payload.write_text(original.model_dump_json())
    worker = """
from pathlib import Path
import json,os
from context_engineering.config import Settings
from context_engineering.contracts import InvestigationInput
from context_engineering.storage.runtime import open_persistent_runtime
from context_engineering.investigation.service import load_scenario,run_incident_service
from context_engineering.tools.diagnostics import Diagnostics
from tests.fixtures.chat import FixtureModel
original=InvestigationInput.model_validate_json(Path(os.environ['CASE_INPUT']).read_text())
request=original if os.environ['CASE_MODE']=='start' else InvestigationInput(identity=original.identity,mode='resume')
settings=Settings(_env_file=None,database_url=os.environ['TEST_DATABASE_URL'],artifact_dir=Path(os.environ['CASE_ARTIFACTS']))
with run_incident_service(load_scenario('leaky')) as server:
 with open_persistent_runtime(settings,adapter=FixtureModel('leaky')) as runtime:
  result=runtime.run(request,Diagnostics(server.base_url),pause_after_diagnostics=request.mode=='start')
  print(json.dumps({'status':result['status'],'calls':len(runtime.adapter.calls)}))
"""
    env = {**os.environ, "CASE_INPUT": str(payload), "CASE_ARTIFACTS": str(settings.artifact_dir)}
    results = []
    for mode in ["start", "resume"]:
        completed = subprocess.run([sys.executable, "-c", worker], cwd=ROOT, env={**env, "CASE_MODE": mode},
                                   capture_output=True, text=True, timeout=60)
        assert completed.returncode == 0, completed.stderr
        results.append(json.loads(completed.stdout.strip()))
    assert results == [{"status": "waiting", "calls": 1}, {"status": "completed", "calls": 3}]


def test_receipt_restores_scenario_and_identity(settings, tmp_path):
    from context_engineering.investigation.runner import SessionReceipt, run_investigation
    session = tmp_path / "receipt.json"
    common = {"session_path": session, "settings": settings, "adapter": FixtureModel("leaky")}
    first = run_investigation(
        mode="start", scenario_name="leaky",
        request_text="Investigate", pause_after_diagnostics=True, **common,
    )
    receipt = SessionReceipt.model_validate_json(session.read_text())
    assert first.state["status"] == "waiting" and len(list((tmp_path / "sessions").glob("*.json"))) == 1
    common["adapter"] = FixtureModel("leaky")
    second = run_investigation(
        mode="resume", scenario_name="does-not-exist", request_text="must be ignored", **common,
    )
    assert second.state["status"] == "completed"
    assert second.state["identity"] == receipt.request.identity
    assert second.state["goal"] == "Investigate" and len(second.calls) == 3


def test_unfinished_task_and_changed_request_cannot_be_overwritten(settings):
    original = request()
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            runtime.run(original, Diagnostics(server.base_url), pause_after_diagnostics=True)
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            changed = original.model_copy(update={"request": "different", "run_id": new_id("run")})
            with pytest.raises(PersistenceConflict, match="different request"):
                runtime.run(changed, Diagnostics(server.base_url))
            another = InvestigationInput(
                mode="start", identity=original.identity.model_copy(update={"task_id": "other"}),
                request_id=new_id("req"), request="Another task",
            )
            with pytest.raises(PersistenceConflict, match="unfinished task"):
                runtime.run(another, Diagnostics(server.base_url))


def test_operation_arguments_and_history_are_immutable_on_retry(settings):
    original = request()
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        manifest = manifest_for(prepare_foundation(settings), "fixture", "checkout_demo")
        manifest["constraints"] = []
        runtime.persistence.database.create_task(original, manifest)
        journal = runtime.persistence.operations
        journal.execute(original.identity, original.run_id, "call", "test", {"value": 1}, "target", lambda _: {"ok": True})
        with pytest.raises(PersistenceConflict, match="different arguments"):
            journal.execute(original.identity, original.run_id, "call", "test", {"value": 2}, "target", lambda _: pytest.fail())
        events = runtime.persistence.history.list_thread(original.identity)
        with pytest.raises(PersistenceConflict, match="different contents"):
            runtime.persistence.history.record(events[0].model_copy(update={"content": "changed"}))


def test_task_manifest_and_checkpoint_exclude_credentials(settings):
    original = request()
    settings = Settings(
        _env_file=None, **settings.model_dump(), database_url=settings.database_url,
        deepseek_api_key="must-not-be-persisted",
    )
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            state = runtime.run(original, Diagnostics(server.base_url), pause_after_diagnostics=True)
            manifest = runtime.persistence.database.get_task(original.identity)["manifest"]
            assert "deepseek_api_key" not in manifest["settings"]
            assert "database_url" not in manifest["settings"]
            assert "must-not-be-persisted" not in json.dumps(manifest)
            assert "must-not-be-persisted" not in repr(state)
