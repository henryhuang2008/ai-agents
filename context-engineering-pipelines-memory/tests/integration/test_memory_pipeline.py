"""Stages 4–7 against real PostgreSQL; every model call is an explicit fixture."""

from datetime import timedelta
from pathlib import Path
import json

import pytest

pytest.importorskip("psycopg")
from context_engineering.contracts import Scope, SourceReference, new_id, utc_now
from context_engineering.memory.models import MemoryQuery, SemanticMemory, ProceduralMemory
from context_engineering.memory.validation import CANONICAL_STEPS
from context_engineering.storage.lifecycle import LifecycleService
from context_engineering.storage.postgres import PersistenceConflict, task_key
from context_engineering.storage.runtime import open_persistent_runtime
from context_engineering.investigation.service import load_scenario, run_incident_service
from context_engineering.history.models import HistoryEvent
from context_engineering.tools.diagnostics import Diagnostics
from tests.fixtures.chat import FixtureModel
from tests.integration.test_persistence import settings, request, resume, service, ROOT

pytestmark = pytest.mark.postgres


def scope_of(identity):
    return Scope(owner_id=identity.owner_id, project_id=identity.project_id)


def another(original, *, thread=True):
    from context_engineering.contracts import InvestigationInput
    return InvestigationInput(
        mode="start", request_id=new_id("req"), request=original.request,
        identity=original.identity.model_copy(update={"thread_id": new_id("thread") if thread else original.identity.thread_id, "task_id": new_id("task")}),
    )


def run(settings, original, scenario="leaky", **kwargs):
    with run_incident_service(load_scenario(scenario)) as server:
        with open_persistent_runtime(settings, adapter=FixtureModel(scenario)) as runtime:
            state = runtime.run(original, Diagnostics(server.base_url), **kwargs)
    return state


def test_all_types_persist_and_second_conversation_retrieves_only_verified_records(settings):
    first = request()
    one = run(settings, first)
    two = run(settings, another(first))
    assert two["selected_memory_ids"] and two["identity"].thread_id != one["identity"].thread_id
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        memory = runtime.persistence.memory
        records = list(memory.store.scan(scope_of(first.identity)))
        assert {record.memory_type for record, _ in records if record.verification_status == "verified"} == {"episodic", "semantic", "procedural"}
        query = MemoryQuery(scope=scope_of(first.identity), keywords=["checkout"], limit=20)
        retrieved = memory.retrieve(query)
        assert all(record.verification_status == "verified" for record in retrieved)
        assert not memory.retrieve(MemoryQuery(scope=Scope(owner_id="foreign", project_id="project"), keywords=["checkout"]))
        assert not memory.retrieve(MemoryQuery(scope=query.scope, keywords=["completelyunrelated"]))


def test_fact_supersession_current_evidence_and_context_traces(settings):
    first = request()
    run(settings, first)
    second = another(first)
    healthy = run(settings, second, "healthy")
    assert healthy["report"].outcome != "resolved"
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        memory = runtime.persistence.memory
        query = MemoryQuery(scope=scope_of(first.identity), memory_types=["semantic"], service="checkout", fact_key="connections.release_enabled")
        current = memory.retrieve(query)
        assert len(current) == 1 and current[0].value is True and current[0].version == 2
        old = [record for record, _ in memory.store.scan(query.scope) if record.memory_id == current[0].supersedes_id][0]
        assert old.value is False and old.superseded_at is not None
        traces = runtime.persistence.database.connection.execute(
            "SELECT * FROM context_memory.call_traces WHERE (owner_id,project_id,thread_id,task_id)=(%s,%s,%s,%s) ORDER BY created_at",
            task_key(second.identity),
        ).fetchall()
        assert len(traces) == 4 and any(trace["metadata"]["memory_ids"] for trace in traces)
        assert old.memory_id not in traces[1]["metadata"]["memory_ids"]  # Dropped once healthy evidence arrived.
        assert all(trace["metadata"]["input_bound"] <= settings.context_input_tokens for trace in traces)
        assert all(trace["metadata"]["release_id"] for trace in traces)
        expected_sources = {item["source"]["source_id"] for item in healthy["observations"]}
        assert set(traces[2]["metadata"]["source_event_ids"]) == expected_sources


def test_replayed_memory_finalization_is_idempotent(settings):
    first = request()
    state = run(settings, first)
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        before = list(runtime.persistence.memory.store.scan(scope_of(first.identity)))
        assert runtime.persistence.memory.finalize(state) == state["saved_memory_ids"]
        after = list(runtime.persistence.memory.store.scan(scope_of(first.identity)))
        assert len(before) == len(after)


def test_unknown_evidence_false_facts_and_unvalidated_procedures_are_rejected(settings):
    original = request()
    state = run(settings, original)
    base = dict(scope=scope_of(original.identity), service="checkout", content="A claim",
                sources=[state["observations"][0]["source"]])
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        memory = runtime.persistence.memory
        with pytest.raises(ValueError, match="exactly match"):
            memory.save_fact(SemanticMemory(**base, fact_key="database.pool_size", value=999), original.identity)
        with pytest.raises(ValueError, match="source does not exist"):
            memory.save_candidate(SemanticMemory(**{**base, "sources": [{"kind": "event", "source_id": "unknown"}]}, fact_key="x", value=1), original.identity)
        with pytest.raises(ValueError, match="workflow"):
            memory.save_procedure(ProceduralMemory(**base, applicability="checkout connection timeouts", steps=["restart_production"]), original.identity)
        candidate = SemanticMemory(**base, fact_key="candidate-only", value=1).model_copy(update={
            "version": 999, "supersedes_id": "invented", "superseded_at": utc_now()})
        key = memory.save_candidate(candidate, original.identity)
        saved = memory.store.get(candidate.scope, "semantic", key)["record"]
        assert saved["version"] == 1 and saved["supersedes_id"] is None and saved["superseded_at"] is None


def test_explicit_preference_expiry_delete_and_trace_invalidation(settings):
    original = request()
    state = run(settings, original)
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        history = runtime.persistence.history
        event = history.record(HistoryEvent(
            identity=original.identity, run_id=original.run_id, sequence=1, kind="user", content="Please use English",
            data={"preferences": {"preference.language": "English"}},
        ))
        record = SemanticMemory(scope=scope_of(original.identity), fact_key="preference.language", value="English",
            content="language", sources=[SourceReference(kind="event", source_id=event.event_id)])
        memory = runtime.persistence.memory
        key = memory.save_preference(record, original.identity)
        query = MemoryQuery(scope=record.scope, memory_types=["semantic"], fact_key="preference.language")
        assert memory.retrieve(query)[0].verification_status == "user_stated"
        memory.expire(record.scope, "semantic", key)
        assert memory.retrieve(query) == []
        memory.delete(record.scope, "semantic", key)
        assert memory.store.get(record.scope, "semantic", key) is None


def test_pending_store_write_is_reconciled_after_failure(settings, monkeypatch):
    original = request()
    state = run(settings, original)
    record = SemanticMemory(scope=scope_of(original.identity), content="candidate", fact_key="new_candidate", value=1,
                            sources=[SourceReference.model_validate(state["observations"][0]["source"])])
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        memory = runtime.persistence.memory
        real_put = memory.store.put
        def fail(*args, **kwargs):
            raise RuntimeError("simulated Store outage")
        monkeypatch.setattr(memory.store, "put", fail)
        with pytest.raises(RuntimeError, match="Store outage"):
            memory.save_candidate(record, original.identity)
        monkeypatch.setattr(memory.store, "put", real_put)
        key = memory.save_candidate(record, original.identity)
        assert memory.store.get(record.scope, "semantic", key)
        assert runtime.persistence.database.connection.execute(
            "SELECT count(*) AS value FROM context_memory.memory_jobs WHERE owner_id=%s AND status='pending'",
            (original.identity.owner_id,),
        ).fetchone()["value"] == 0


def test_long_conversation_summary_retains_constraints_history_and_resume(settings):
    settings = settings.model_copy(update={"recent_message_limit": 3, "summary_trigger_tokens": 1000})
    first = request()
    one = run(settings, first)
    second = another(first, thread=False)
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            paused = runtime.run(second, Diagnostics(server.base_url), pause_after_diagnostics=True)
            summary = paused["summary"]
            assert summary.text and summary.last_sequence < paused["events"][0].sequence
            assert "Read-only diagnostics" in summary.text
            history = runtime.persistence.history.list_thread(second.identity)
            assert sum(event.kind == "user" for event in history) == 2
            assert len(history) > len(paused["messages"])
            traces = runtime.persistence.database.connection.execute(
                "SELECT metadata FROM context_memory.call_traces WHERE owner_id=%s AND thread_id=%s AND purpose='summary'",
                (second.identity.owner_id, second.identity.thread_id),
            ).fetchall()
            assert traces and all(row["metadata"]["summary_batch_coverage"] for row in traces)
            assert all(second.request_id not in row["metadata"]["source_event_ids"] for row in traces)
        model = FixtureModel("leaky")
        with open_persistent_runtime(settings, adapter=model) as runtime:
            done = runtime.run(resume(second), Diagnostics(server.base_url))
            assert done["summary"] == summary
            assert all(call.purpose != "summary" for call in model.calls)


def test_missing_pinned_release_fails_before_model_call(settings):
    original = request()
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            runtime.run(original, Diagnostics(server.base_url), pause_after_diagnostics=True)
            record = runtime.persistence.database.get_task(original.identity)
            release_id = record["manifest"]["prompt_release_id"]
        (settings.prompt_release_dir / f"{release_id}.json").unlink()
        model = FixtureModel("leaky")
        with open_persistent_runtime(settings, adapter=model) as runtime:
            with pytest.raises(PersistenceConflict, match="release is unavailable"):
                runtime.run(resume(original), Diagnostics(server.base_url))
        assert not model.calls


def test_retention_preview_protects_evidence_and_explicit_purge_invalidates_derivatives(settings):
    original = request()
    run(settings, original)
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        lifecycle = LifecycleService(runtime.persistence, settings)
        scope = scope_of(original.identity)
        preview = lifecycle.cleanup(scope, now=utc_now() + timedelta(days=100))
        assert preview["threads"] == []  # Live memories still depend on the original evidence.
        report = lifecycle.purge_thread(original.identity)
        assert report["memories"] >= 5 and report["artifacts"] == 3
        assert not runtime.persistence.memory.retrieve(MemoryQuery(scope=scope, keywords=["checkout"]))
        assert runtime.persistence.history.list_thread(original.identity) == []


def test_explicit_preference_reaches_new_conversation_without_keyword_match(settings):
    original = request()
    run(settings, original)
    with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
        event = runtime.persistence.history.record(HistoryEvent(
            identity=original.identity, run_id=original.run_id, sequence=1, kind="user", content="Use English",
            data={"preferences": {"preference.language": "English"}},
        ))
        key = runtime.persistence.memory.save_preference(SemanticMemory(
            scope=scope_of(original.identity), content="language", fact_key="preference.language", value="English",
            sources=[SourceReference(kind="event", source_id=event.event_id)],
        ), original.identity)
    second = another(original)
    result = run(settings, second)
    assert key in result["selected_memory_ids"]


def test_resuming_old_observations_does_not_replace_newer_project_facts(settings):
    seed = request()
    run(settings, seed, "healthy")
    original = another(seed)
    with service() as server:
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            runtime.run(original, Diagnostics(server.base_url), pause_after_diagnostics=True)
        run(settings, another(original), "healthy")  # Reconfirms the same value after the old observation.
        with open_persistent_runtime(settings, adapter=FixtureModel("leaky")) as runtime:
            runtime.run(resume(original), Diagnostics(server.base_url))
            facts = runtime.persistence.memory.retrieve(MemoryQuery(
                scope=scope_of(original.identity), memory_types=["semantic"], fact_key="connections.release_enabled"))
            assert len(facts) == 1 and facts[0].value is True
