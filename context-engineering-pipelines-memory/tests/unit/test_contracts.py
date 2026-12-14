from datetime import timedelta

import pytest
from pydantic import ValidationError

from context_engineering.contracts import InvestigationInput, TaskIdentity, utc_now
from context_engineering.graph.state import ConversationSummary
from context_engineering.history.models import HistoryEvent
from context_engineering.memory.models import (
    EpisodicMemory, IncidentReport, MemoryExtraction, MemoryQuery, ProceduralMemory, SemanticMemory,
)


def identity():
    return TaskIdentity(owner_id="owner_1", project_id="project_1", thread_id="thread_1", task_id="task_1")


def source():
    return {"kind": "event", "source_id": "event_1"}


def fact(**overrides):
    values = dict(
        scope={"owner_id": "owner_1", "project_id": "project_1"},
        content="Checkout pool size is 20", sources=[source()],
        fact_key="database.pool_size", value=20, service="checkout",
    )
    values.update(overrides)
    return SemanticMemory(**values)


def test_start_requires_stable_request_identity_and_resume_cannot_resubmit():
    request = InvestigationInput(identity=identity(), mode="start", request_id="request_1", request="Investigate")
    assert request.identity.task_id == "task_1"
    assert InvestigationInput(identity=identity(), mode="resume").request is None
    with pytest.raises(ValidationError):
        InvestigationInput(identity=identity(), mode="start", request="Investigate")
    with pytest.raises(ValidationError):
        InvestigationInput(identity=identity(), mode="resume", request_id="request_1", request="Investigate")


def test_history_round_trip_and_tool_operation_pair():
    event = HistoryEvent(
        event_id="event_1", identity=identity(), run_id="run_1", sequence=1,
        kind="tool_result", content="Connections 20/20", tool_call_id="call_1", operation_id="op_1",
    )
    assert HistoryEvent.model_validate_json(event.model_dump_json()) == event
    with pytest.raises(ValidationError):
        HistoryEvent(identity=identity(), run_id="run_1", sequence=2, kind="tool_result")


def test_all_memory_types_round_trip_as_untrusted_candidates():
    common = dict(scope=fact().scope, sources=[source()])
    episode = EpisodicMemory(
        **common, content="Pool exhaustion observed", situation="Checkout timeout",
        actions=["Inspect active connections"], outcome="Connections are 20/20; cause unverified",
    )
    procedure = ProceduralMemory(
        **common, content="Inspect pool saturation", applicability="Connection timeouts",
        steps=["Read connection count", "Inspect connection cleanup"],
    )
    output = MemoryExtraction(identity=identity(), candidates=[episode, fact(), procedure])
    parsed = MemoryExtraction.model_validate_json(output.model_dump_json())
    assert [item.memory_type for item in parsed.candidates] == ["episodic", "semantic", "procedural"]


def test_extractor_cannot_promote_its_own_memory_or_change_scope():
    now = utc_now()
    verified_fact = fact(verification_status="verified", verified_at=now, updated_at=now, created_at=now)
    with pytest.raises(ValidationError, match="cannot promote"):
        MemoryExtraction(identity=identity(), candidates=[verified_fact])
    with pytest.raises(ValidationError, match="scope must match"):
        MemoryExtraction(identity=identity(), candidates=[fact(scope={"owner_id": "other", "project_id": "project_1"})])


def test_memories_require_sources_and_valid_lifecycle():
    with pytest.raises(ValidationError):
        fact(sources=[])
    with pytest.raises(ValidationError):
        fact(verification_status="verified")
    now = utc_now()
    with pytest.raises(ValidationError):
        fact(created_at=now, expires_at=now - timedelta(days=1))
    with pytest.raises(ValidationError):
        fact(created_at=now.replace(tzinfo=None))


def test_lookup_cannot_request_candidates_or_unbounded_scope_only_results():
    scope = fact().scope
    with pytest.raises(ValidationError):
        MemoryQuery(scope=scope)
    with pytest.raises(ValidationError):
        MemoryQuery(scope=scope, keywords=["timeout"], eligible_statuses=["candidate"])
    query = MemoryQuery(scope=scope, service="checkout", fact_key="database.pool_size")
    assert query.limit == 5
    assert "verified" in query.eligible_statuses


def test_summary_requires_source_coverage_and_prompt_reference():
    with pytest.raises(ValidationError):
        ConversationSummary(text="Previous findings")
    with pytest.raises(ValidationError):
        ConversationSummary(text="Previous findings", first_sequence=4, last_sequence=1)
    summary = ConversationSummary(
        text="The user requires read-only diagnostics", first_sequence=1, last_sequence=4,
        prompt={"name": "conversation_summary", "version": "0.1.0", "content_hash": "0" * 64},
    )
    assert summary.last_sequence == 4


def test_resolved_report_requires_evidence_linked_findings():
    with pytest.raises(ValidationError):
        IncidentReport(identity=identity(), summary="Fixed", outcome="resolved")
    assert IncidentReport(identity=identity(), summary="Need diagnostics", outcome="inconclusive").findings == []
    assert MemoryExtraction.model_json_schema()["properties"]["candidates"]
    assert IncidentReport.model_json_schema()["properties"]["outcome"]
