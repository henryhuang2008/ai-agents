import pytest
from langsmith import Client
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.agent.runner import execute_agent
from db.models import ToolExecution
from tests import test_agent as fixtures
from tests.test_agent import FixtureProvider, SimulatedWorkerLoss, create_run

agent_settings = fixtures.agent_settings
seeded = fixtures.seeded
saver = fixtures.saver


def test_export_failure_and_approval_resume_preserve_correlation(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    posted = []

    def unavailable(self, **kwargs):
        posted.append(kwargs)
        raise RuntimeError("export unavailable")

    monkeypatch.setattr(Client, "create_run", unavailable)
    monkeypatch.setattr(Client, "update_run", lambda *args, **kwargs: None)

    def fixture_client(**kwargs):
        return Client(
            **{
                **kwargs,
                "auto_batch_tracing": False,
                "info": {},
                "api_url": "https://trace.invalid",
            }
        )

    settings = agent_settings.model_copy(
        update={"langsmith_tracing": True, "langsmith_api_key": SecretStr("fake-trace")}
    )
    identifier = create_run(client, signed_in, settings, monkeypatch)
    provider = FixtureProvider(recommendation="propose_rollback")
    for phase in range(2):
        assert execute_agent(
            session_factory,
            identifier,
            settings,
            transport=provider,
            checkpointer=saver,
            trace_client_factory=fixture_client,
        )
        if phase == 0:
            approval = client.get(f"/api/investigations/{identifier}/controls").json()["approvals"][
                0
            ]
            assert (
                client.post(
                    f"/api/investigations/{identifier}/approvals/{approval['id']}",
                    json={"decision": "approve", "proposal_hash": approval["proposal_hash"]},
                    headers=signed_in,
                ).status_code
                == 200
            )
    record = client.get(f"/api/investigations/{identifier}").json()
    assert record["status"] == "completed" and len(provider.calls) == 2
    roots = [item for item in posted if not item.get("parent_run_id")]
    assert len(roots) == 2
    assert all(item["extra"]["metadata"]["investigation_id"] == str(identifier) for item in roots)
    assert all(item["extra"]["metadata"]["request_id"] == record["request_id"] for item in roots)


def test_database_tool_interruption_reuses_saved_reads(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    from app.agent import executor

    definition = executor.DEFINITIONS["search_logs"]

    def failed(*args, **kwargs):
        raise OperationalError("synthetic query", {}, ConnectionError("private error"))

    monkeypatch.setitem(executor.DEFINITIONS, "search_logs", (definition[0], failed, definition[2]))
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    provider = FixtureProvider()
    with pytest.raises(OperationalError):
        execute_agent(
            session_factory, identifier, agent_settings, transport=provider, checkpointer=saver
        )
    monkeypatch.setitem(executor.DEFINITIONS, "search_logs", definition)
    execute_agent(
        session_factory, identifier, agent_settings, transport=provider, checkpointer=saver
    )
    assert client.get(f"/api/investigations/{identifier}").json()["status"] == "escalated"
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(ToolExecution)) == 4


def test_partial_provider_stream_has_no_approval_or_automatic_replay(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    base = FixtureProvider(recommendation="propose_rollback", delay=0.001)

    async def interrupted(**kwargs):
        result = await base(**kwargs)
        if not kwargs.get("stream"):
            return result

        async def broken():
            count = 0
            async for chunk in result:
                yield chunk
                count += 1
                if count == 5:
                    raise ConnectionError("private upstream payload")

        return broken()

    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    execute_agent(
        session_factory, identifier, agent_settings, transport=interrupted, checkpointer=saver
    )
    record = client.get(f"/api/investigations/{identifier}").json()
    assert record["status"] == "failed" and record["error_code"] == "stream_interrupted"
    assert len(base.calls) == 2 and record["report"] is None
    messages = client.get(f"/api/investigations/{identifier}/messages").json()
    assert any(message["status"] == "interrupted" and message["content"] for message in messages)
    assert not client.get(f"/api/investigations/{identifier}/controls").json()["approvals"]


def test_crash_before_interrupt_recovers_an_already_saved_decision(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    from app.agent import graph

    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    provider = FixtureProvider(recommendation="propose_rollback")
    interrupt = graph.interrupt
    monkeypatch.setattr(
        graph, "interrupt", lambda *args: (_ for _ in ()).throw(SimulatedWorkerLoss())
    )
    with pytest.raises(SimulatedWorkerLoss):
        execute_agent(
            session_factory, identifier, agent_settings, transport=provider, checkpointer=saver
        )
    approval = client.get(f"/api/investigations/{identifier}/controls").json()["approvals"][0]
    assert (
        client.post(
            f"/api/investigations/{identifier}/approvals/{approval['id']}",
            json={"decision": "approve", "proposal_hash": approval["proposal_hash"]},
            headers=signed_in,
        ).status_code
        == 200
    )
    monkeypatch.setattr(graph, "interrupt", interrupt)
    execute_agent(
        session_factory, identifier, agent_settings, transport=provider, checkpointer=saver
    )
    assert client.get(f"/api/investigations/{identifier}").json()["status"] == "completed"
    assert len(provider.calls) == 2
