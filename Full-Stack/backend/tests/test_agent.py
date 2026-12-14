import asyncio
import json
import sqlite3
import uuid
from datetime import timedelta

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from pydantic import SecretStr
from sqlalchemy import func, select

from app.agent.checkpoints import postgres_saver
from app.agent.executor import ToolExecutor
from app.agent.runner import execute_agent
from app.agent.store import RunScope, RunStore
from app.core.config import ROOT, get_settings
from app.core.tracing import trace_run
from app.data.contracts import TimeRange
from db.models import EvidenceItem, ModelCall, ToolExecution, utcnow
from db.seeding import dataset_id, read_scenario, seed_scenario
from ingest.indexer import ingest_directory

WINDOW = {"start": "2026-12-04T05:55:00Z", "end": "2026-12-04T06:15:00Z"}


@pytest.fixture
def agent_settings():
    return get_settings().model_copy(
        update={"deepseek_api_key": SecretStr("fake-key-for-tests"), "langsmith_tracing": False}
    )


@pytest.fixture
def seeded(session_factory):
    with session_factory.begin() as db:
        for slug in ("faulty-deployment", "database-slowdown", "insufficient-evidence"):
            seed_scenario(db, read_scenario(ROOT / "data/scenarios" / slug / "scenario.json"))
        assert not ingest_directory(db, ROOT / "data/runbooks").errors


@pytest.fixture
def saver(session_factory):
    if session_factory.kw["bind"].dialect.name == "postgresql":
        with postgres_saver(session_factory.kw["bind"], setup=True) as checkpointer:
            yield checkpointer
    else:
        with sqlite3.connect(":memory:", check_same_thread=False) as connection:
            yield SqliteSaver(connection)


def create_run(client, headers, settings, monkeypatch, slug="faulty-deployment"):
    from app.api.routes import investigations

    monkeypatch.setattr(investigations, "get_settings", lambda: settings)
    response = client.post(
        "/api/investigations",
        json={
            "prompt": "Investigate the checkout errors using the selected operational evidence.",
            "mode": "agent",
            "scope": {
                "dataset_id": str(dataset_id(slug)),
                "service": "checkout-api",
                "environment": "production",
                "time_range": WINDOW,
            },
        },
        headers=headers,
    )
    assert response.status_code == 202, response.text
    return uuid.UUID(response.json()["id"])


class FixtureProvider:
    def __init__(
        self,
        *,
        bad_citation=False,
        tool_call=False,
        crash=False,
        recommendation="escalate",
        delay=0.0,
    ):
        self.calls = []
        self.bad_citation = bad_citation
        self.tool_call = tool_call
        self.crash = crash
        self.recommendation = recommendation
        self.delay = delay

    async def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if self.tool_call and len(self.calls) == 1:
            message = {
                "content": "",
                "tool_calls": [
                    {
                        "id": "extra-read",
                        "type": "function",
                        "function": {
                            "name": "search_logs",
                            "arguments": json.dumps(
                                {
                                    "service": "checkout-api",
                                    "environment": "production",
                                    "time_range": WINDOW,
                                    "query": "timeout",
                                    "limit": 2,
                                }
                            ),
                        },
                    }
                ],
            }
            reason = "tool_calls"
        elif kwargs.get("response_format"):
            if self.crash:
                self.crash = False
                raise SimulatedWorkerLoss()
            envelopes = [
                json.loads(message["content"])
                for message in kwargs["messages"]
                if message["role"] == "tool" and "summary_ref" in message["content"]
            ]
            deployments = next(e for e in envelopes if e["tool"] == "list_deployments")
            logs = next(e for e in envelopes if e["tool"] == "search_logs")
            health = next(e for e in envelopes if e["tool"] == "get_service_health")
            missing = bool(health["result"]["missing_metrics"])
            refs = [logs["result"]["items"][0]["evidence_ref"], health["summary_ref"]]
            if deployments["result"]["items"]:
                refs.append(deployments["result"]["items"][0]["evidence_ref"])
            report = {
                "outcome": "insufficient_evidence" if missing else "diagnosed",
                "diagnosis": "Evidence is incomplete."
                if missing
                else "Operational evidence supports a scoped incident finding.",
                "confidence": "low" if missing else "medium",
                "findings": [
                    {
                        "summary": "The observed logs and health windows support this finding.",
                        "evidence_refs": ["invented-reference"] if self.bad_citation else refs,
                    }
                ],
                "uncertainties": ["Dependency metrics are missing."] if missing else [],
                "recommendation": {
                    "action": self.recommendation,
                    "description": (
                        "Propose rolling back the retrieved deployment "
                        "to its previous version for review."
                        if self.recommendation == "propose_rollback"
                        else "Escalate with the evidence summary."
                    ),
                    "evidence_refs": refs,
                },
            }
            if self.delay:
                report["diagnosis"] = (
                    "The retrieved logs and metric windows support a scoped incident finding. "
                    "Review the saved deployment, log, and health evidence "
                    "together before choosing "
                    "a recovery step. The findings below identify the exact sources used, while "
                    "uncertainties describe what these observations cannot establish."
                )
            message, reason = {"content": json.dumps(report)}, "stop"
        else:
            message, reason = {"content": "READY"}, "stop"
        if kwargs.get("stream"):

            async def chunks():
                content = message["content"]
                for offset in range(0, len(content), 70):
                    if self.delay:
                        await asyncio.sleep(self.delay)
                    yield {
                        "choices": [
                            {
                                "delta": {"content": content[offset : offset + 70]},
                                "finish_reason": None,
                            }
                        ]
                    }
                yield {
                    "choices": [{"delta": {}, "finish_reason": reason}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
                }

            return chunks()
        return {
            "choices": [{"finish_reason": reason, "message": message}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
        }


class SimulatedWorkerLoss(BaseException):
    pass


@pytest.mark.parametrize(
    "slug", ["faulty-deployment", "database-slowdown", "insufficient-evidence"]
)
def test_agent_uses_real_tools_and_saves_cited_report(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch, slug
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch, slug)
    provider = FixtureProvider(tool_call=True)
    assert execute_agent(
        session_factory, identifier, agent_settings, transport=provider, checkpointer=saver
    )
    record = client.get(f"/api/investigations/{identifier}").json()
    assert record["status"] == "escalated", record["result"]
    assert record["report"]["outcome"] == (
        "insufficient_evidence" if slug == "insufficient-evidence" else "diagnosed"
    )
    with session_factory() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ToolExecution)
                .where(ToolExecution.investigation_id == identifier)
            )
            == 5
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(EvidenceItem)
                .where(EvidenceItem.investigation_id == identifier)
            )
            > 4
        )
        calls = list(db.scalars(select(ModelCall).where(ModelCall.investigation_id == identifier)))
        assert len(calls) == 3 and all(call.status == "succeeded" for call in calls)
        assert all(call.cost_usd is None for call in calls)
    assert not execute_agent(
        session_factory, identifier, agent_settings, transport=provider, checkpointer=saver
    )
    assert len(provider.calls) == 3


def test_unknown_citations_fail_safely(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    execute_agent(
        session_factory,
        identifier,
        agent_settings,
        transport=FixtureProvider(bad_citation=True),
        checkpointer=saver,
    )
    record = client.get(f"/api/investigations/{identifier}").json()
    assert record["status"] == "failed" and record["error_code"] == "invalid_citations"
    assert record["report"] is None


def test_checkpoint_resume_keeps_scope_and_reuses_baseline(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    provider = FixtureProvider(crash=True)
    with pytest.raises(SimulatedWorkerLoss):
        execute_agent(
            session_factory, identifier, agent_settings, transport=provider, checkpointer=saver
        )
    assert client.get(f"/api/investigations/{identifier}").json()["status"] == "running"
    changed_defaults = agent_settings.model_copy(
        update={"llm_provider": "openai", "llm_model": "openai/disabled"}
    )
    execute_agent(
        session_factory, identifier, changed_defaults, transport=provider, checkpointer=saver
    )
    record = client.get(f"/api/investigations/{identifier}").json()
    assert record["status"] == "escalated", record["result"]
    assert record["provider"] == "deepseek"
    assert len(provider.calls) == 3
    with session_factory() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ToolExecution)
                .where(ToolExecution.investigation_id == identifier)
            )
            == 4
        )
    sequences = [
        event["sequence"] for event in client.get(f"/api/investigations/{identifier}/events").json()
    ]
    assert sequences == list(range(1, len(sequences) + 1))


def test_scope_tampering_and_recovery_tools_are_not_executed(
    client, signed_in, seeded, session_factory, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    scope = RunScope(
        identifier,
        dataset_id("faulty-deployment"),
        "checkout-api",
        "production",
        TimeRange.model_validate(WINDOW),
        utcnow() + timedelta(seconds=30),
        3,
        5,
        10,
        0,
    )
    executor = ToolExecutor(RunStore(session_factory, scope))
    for i, (name, args) in enumerate(
        [
            ("rollback", {}),
            (
                "search_logs",
                {"service": "payments-api", "environment": "production", "time_range": WINDOW},
            ),
            (
                "search_logs",
                {"service": "checkout-api", "environment": "staging", "time_range": WINDOW},
            ),
        ]
    ):
        assert "error" in executor.run(name, args, f"invalid/{i}", {})["result"]


def test_missing_key_rejected_before_queueing(client, signed_in, seeded):
    response = client.post(
        "/api/investigations",
        headers=signed_in,
        json={
            "prompt": "Investigate checkout errors with the scoped data",
            "mode": "agent",
            "scope": {
                "dataset_id": str(dataset_id("faulty-deployment")),
                "service": "checkout-api",
                "environment": "production",
                "time_range": WINDOW,
            },
        },
    )
    assert response.status_code == 503 and "DEEPSEEK_API_KEY" in response.text


def test_disabled_tracing_never_constructs_a_client(agent_settings):
    def forbidden(**kwargs):
        raise AssertionError("Tracing client must not be created")

    with trace_run(agent_settings, uuid.uuid4(), {}, client_factory=forbidden) as config:
        assert config["callbacks"] == []


def test_tracing_initialization_failure_does_not_break_run(agent_settings):
    enabled = agent_settings.model_copy(
        update={"langsmith_tracing": True, "langsmith_api_key": SecretStr("fake-trace-key")}
    )

    def failing(**kwargs):
        assert kwargs["hide_inputs"] and kwargs["hide_outputs"]
        raise RuntimeError("Exporter unavailable")

    with trace_run(enabled, uuid.uuid4(), {}, client_factory=failing) as config:
        assert config["callbacks"] == []


def test_tracing_context_enables_exactly_one_exporter(agent_settings, monkeypatch):
    from langchain_core.runnables import RunnableLambda
    from langsmith import Client, get_tracing_context

    exported = []

    def create_run(self, **kwargs):
        exported.append(kwargs)

    monkeypatch.setattr(Client, "create_run", create_run)
    monkeypatch.setattr(Client, "update_run", lambda *args, **kwargs: None)
    enabled = agent_settings.model_copy(
        update={
            "langsmith_tracing": True,
            "langsmith_api_key": SecretStr("fake-trace-key"),
        }
    )

    def fixture_client(**kwargs):
        return Client(
            **{
                **kwargs,
                "auto_batch_tracing": False,
                "info": {},
                "api_url": "https://trace.invalid",
            }
        )

    with trace_run(enabled, uuid.uuid4(), {}, client_factory=fixture_client) as config:
        assert get_tracing_context()["enabled"] is True
        assert len(config["callbacks"]) == 1
        assert RunnableLambda(lambda value: "done").invoke("test prompt", config=config) == "done"
    assert len(exported) == 1


def test_execution_limits_stop_extra_tools(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    limited = agent_settings.model_copy(update={"agent_max_steps": 2, "agent_max_tool_calls": 4})
    identifier = create_run(client, signed_in, limited, monkeypatch)
    provider = FixtureProvider(tool_call=True)
    execute_agent(session_factory, identifier, limited, transport=provider, checkpointer=saver)
    assert client.get(f"/api/investigations/{identifier}").json()["status"] == "escalated"
    assert len(provider.calls) == 2
    with session_factory() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ToolExecution)
                .where(ToolExecution.investigation_id == identifier)
            )
            == 4
        )


def test_expired_run_never_calls_model(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    from db.models import Investigation

    with session_factory.begin() as db:
        row = db.get(Investigation, identifier)
        row.deadline_at = utcnow() - timedelta(seconds=1)
    provider = FixtureProvider()
    execute_agent(
        session_factory, identifier, agent_settings, transport=provider, checkpointer=saver
    )
    record = client.get(f"/api/investigations/{identifier}").json()
    assert record["error_code"] == "run_timeout"
    assert not provider.calls


def test_run_lock_prevents_duplicate_ownership(session_factory):
    from app.agent.runner import run_lock

    identifier = uuid.uuid4()
    with run_lock(session_factory, identifier) as first:
        assert first
        with run_lock(session_factory, identifier) as duplicate:
            assert not duplicate
    with run_lock(session_factory, identifier) as released:
        assert released


def test_invalid_optional_trace_config_is_isolated(agent_settings):
    from app.core.tracing import trace_configuration_error

    invalid = agent_settings.model_copy(
        update={
            "langsmith_tracing": True,
            "langsmith_api_key": SecretStr("fake-trace-key"),
            "langsmith_workspace_id": "workspace-name-instead-of-uuid",
        }
    )
    assert "UUID" in trace_configuration_error(invalid)

    def forbidden(**kwargs):
        raise AssertionError("Invalid trace config must not construct a client")

    with trace_run(invalid, uuid.uuid4(), {}, client_factory=forbidden) as config:
        assert not config["callbacks"]


def test_agent_options_include_latest_log_and_hide_scenario_slugs(client, signed_in, seeded):
    response = client.get("/api/agent/options")
    assert response.status_code == 200
    payload = response.json()
    assert not payload["available"]
    dataset = next(
        item
        for item in payload["datasets"]
        if item["id"] == str(dataset_id("insufficient-evidence"))
    )
    service = next(item for item in dataset["services"] if item["service"] == "checkout-api")
    assert TimeRange.model_validate(service["time_range"]).end.hour == 6
    assert TimeRange.model_validate(service["time_range"]).end.minute >= 6
    assert "faulty-deployment" not in response.text


def test_agent_options_enumerate_service_environment_pairs(client, signed_in, seeded):
    payload = client.get("/api/agent/options").json()
    dataset = next(
        item for item in payload["datasets"] if item["id"] == str(dataset_id("faulty-deployment"))
    )
    scopes = {(item["service"], item["environment"]): item for item in dataset["services"]}
    assert ("checkout-api", "production") in scopes
    assert ("checkout-api", "staging") in scopes
    assert ("payments-api", "production") in scopes
    staging = TimeRange.model_validate(scopes[("checkout-api", "staging")]["time_range"])
    production = TimeRange.model_validate(scopes[("checkout-api", "production")]["time_range"])
    assert staging.start != production.start
    assert staging.end > staging.start
