from pathlib import Path
import json
import shutil

import pytest
pytest.importorskip("psycopg")

from context_engineering.contracts import new_id
from context_engineering.prompts.releases import ReleaseRegistry
from context_engineering.storage.runtime import open_persistent_runtime
from context_engineering.storage.postgres import task_key
from context_engineering.tools.diagnostics import Diagnostics
from tests.fixtures.chat import FixtureModel
from tests.integration.test_persistence import settings, request, resume, service, ROOT

pytestmark = pytest.mark.postgres


def test_old_task_remains_on_old_release_while_new_task_uses_new_release(settings, tmp_path):
    templates = tmp_path / "templates"
    shutil.copytree(ROOT / "prompts", templates, ignore=shutil.ignore_patterns("releases"))
    settings = settings.model_copy(update={"prompt_dir": templates})
    original = request()
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            first = runtime.run(original, Diagnostics(server.base_url), pause_after_diagnostics=True)
        file = templates / "incident_agent.yaml"
        file.write_text(file.read_text(encoding="utf-8") + "# candidate release\n", encoding="utf-8")
        registry = ReleaseRegistry(settings.prompt_manifest_dir, settings.prompt_release_dir)
        candidate = registry.publish(templates)
        assert candidate != first["prompt_release_id"]
        with open_persistent_runtime(settings.model_copy(update={"prompt_release_id": candidate}), adapter=FixtureModel("leaky")) as runtime:
            done = runtime.run(resume(original), Diagnostics(server.base_url))
            assert done["prompt_release_id"] == first["prompt_release_id"]
        newer = request()
        with open_persistent_runtime(settings.model_copy(update={"prompt_release_id": candidate}), adapter=FixtureModel("leaky")) as runtime:
            new = runtime.run(newer, Diagnostics(server.base_url))
            assert new["prompt_release_id"] == candidate


def test_internal_json_repairs_are_recorded_and_marked_invalid(settings):
    from context_engineering.llm.deepseek import StructuredOutputError
    original = request()
    model = FixtureModel("leaky")
    model.data["report"]["findings"][0]["sources"] = [{"kind": "event", "source_id": "not-a-source"}]
    with service() as server:
        with open_persistent_runtime(settings, adapter=model) as runtime:
            with pytest.raises(StructuredOutputError):
                runtime.run(original, Diagnostics(server.base_url))
            rows = runtime.persistence.database.connection.execute(
                "SELECT * FROM context_memory.call_traces WHERE (owner_id,project_id,thread_id,task_id)=(%s,%s,%s,%s) AND purpose='report' ORDER BY created_at",
                task_key(original.identity),
            ).fetchall()
            assert len(rows) == 2 and all(row["metadata"]["validation_status"] == "invalid" for row in rows)
            assert "not-a-source" in json.dumps(rows[0]["response"])
            assert any("failed schema" in str(message) for message in rows[1]["request"]["messages"])


def test_trace_content_can_be_disabled_and_retention_removes_old_traces(settings):
    from datetime import timedelta
    from context_engineering.contracts import Scope, utc_now
    from context_engineering.storage.lifecycle import LifecycleService
    original = request()
    settings = settings.model_copy(update={"trace_content_enabled": False})
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            runtime.run(original, Diagnostics(server.base_url))
            connection = runtime.persistence.database.connection
            rows = connection.execute("SELECT * FROM context_memory.call_traces WHERE owner_id=%s", (original.identity.owner_id,)).fetchall()
            assert rows and all(row["request"] is None and row["response"] is None for row in rows)
            lifecycle = LifecycleService(runtime.persistence, settings)
            lifecycle.cleanup(Scope(owner_id=original.identity.owner_id, project_id=original.identity.project_id),
                              apply=True, now=utc_now() + timedelta(days=15))
            assert connection.execute("SELECT count(*) AS n FROM context_memory.call_traces WHERE owner_id=%s",
                                      (original.identity.owner_id,)).fetchone()["n"] == 0
