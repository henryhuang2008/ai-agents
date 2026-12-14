import json
import uuid
from datetime import timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select

from app.agent.public_stream import diagnosis_prefix
from app.agent.runner import execute_agent
from db.models import (
    ActionExecution,
    Approval,
    Investigation,
    OutboxEntry,
    utcnow,
)
from tests import test_agent as fixtures
from tests.test_agent import FixtureProvider, SimulatedWorkerLoss, create_run

agent_settings = fixtures.agent_settings
saver = fixtures.saver
seeded = fixtures.seeded


def run_graph(factory, identifier, settings, provider, saver):
    return execute_agent(factory, identifier, settings, transport=provider, checkpointer=saver)


def approval_for(client, identifier):
    response = client.get(f"/api/investigations/{identifier}/controls")
    assert response.status_code == 200
    return response.json()["approvals"][0]


def decision(client, headers, identifier, approval, value="approve", **extra):
    return client.post(
        f"/api/investigations/{identifier}/approvals/{approval['id']}",
        json={"decision": value, "proposal_hash": approval["proposal_hash"], **extra},
        headers=headers,
    )


def test_checkpointed_approval_resumes_once_after_human_wait(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    provider = FixtureProvider(recommendation="propose_rollback")
    assert run_graph(session_factory, identifier, agent_settings, provider, saver)
    assert client.get(f"/api/investigations/{identifier}").json()["status"] == "awaiting_approval"
    approval = approval_for(client, identifier)
    assert approval["parameters"]["simulation"] is True
    assert approval["parameters"]["target_version"] == "v1.7.2"
    assert not run_graph(session_factory, identifier, agent_settings, provider, saver)
    with session_factory.begin() as db:
        db.get(Investigation, identifier).deadline_at = utcnow() - timedelta(days=1)
        assert db.scalar(select(func.count()).select_from(ActionExecution)) == 0
    assert decision(client, signed_in, identifier, approval).status_code == 200
    # A newly built graph resumes from its saved interrupt with no extra provider call.
    resume_settings = agent_settings.model_copy(update={"deepseek_api_key": SecretStr("")})
    assert run_graph(session_factory, identifier, resume_settings, provider, saver)
    assert client.get(f"/api/investigations/{identifier}").json()["status"] == "completed"
    assert len(provider.calls) == 2
    assert decision(client, signed_in, identifier, approval).status_code == 200
    assert decision(client, signed_in, identifier, approval, "reject").status_code == 409
    assert not run_graph(session_factory, identifier, agent_settings, provider, saver)
    with session_factory() as db:
        actions = list(db.scalars(select(ActionExecution)))
        assert len(actions) == 1 and actions[0].verification["simulation"] is True
        assert actions[0].verification["status"] == "passed"
    events = client.get(f"/api/investigations/{identifier}/events").json()
    kinds = [event["type"] for event in events]
    assert (
        kinds.index("approval.decided")
        < kinds.index("action.simulated")
        < kinds.index("action.verified")
    )


def test_rejected_proposal_escalates_without_action(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    provider = FixtureProvider(recommendation="propose_rollback")
    run_graph(session_factory, identifier, agent_settings, provider, saver)
    approval = approval_for(client, identifier)
    assert (
        decision(
            client, signed_in, identifier, approval, "reject", note="Need database owner review"
        ).status_code
        == 200
    )
    run_graph(session_factory, identifier, agent_settings, provider, saver)
    state = client.get(f"/api/investigations/{identifier}/controls").json()
    assert not state["actions"]
    assert "database owner" in state["escalations"][0]["reason"]
    assert client.get(f"/api/investigations/{identifier}").json()["status"] == "escalated"


def test_stale_tampered_or_cancelled_approval_never_executes(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    provider = FixtureProvider(recommendation="propose_rollback")
    run_graph(session_factory, identifier, agent_settings, provider, saver)
    approval = approval_for(client, identifier)
    stale = {**approval, "proposal_hash": "0" * 64}
    assert decision(client, signed_in, identifier, stale).status_code == 409
    with session_factory.begin() as db:
        saved = db.get(Approval, uuid.UUID(approval["id"]))
        saved.parameters = {**saved.parameters, "target_version": "tampered"}
    assert decision(client, signed_in, identifier, approval).status_code == 409
    assert (
        client.post(f"/api/investigations/{identifier}/cancel", headers=signed_in).status_code
        == 200
    )
    assert decision(client, signed_in, identifier, approval).status_code == 409
    assert not run_graph(session_factory, identifier, agent_settings, provider, saver)
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(ActionExecution)) == 0


def test_cancel_queued_and_followup_rules(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    endpoint = f"/api/investigations/{identifier}"
    assert (
        client.post(
            endpoint + "/messages",
            json={"content": "What changed after deployment?"},
            headers=signed_in,
        ).status_code
        == 409
    )
    assert client.post(endpoint + "/cancel").status_code == 403
    assert client.post(endpoint + "/cancel", headers=signed_in).status_code == 200
    assert client.post(endpoint + "/cancel", headers=signed_in).status_code == 200
    provider = FixtureProvider()
    assert not run_graph(session_factory, identifier, agent_settings, provider, saver)
    assert not provider.calls
    follow = client.post(
        endpoint + "/messages",
        json={"content": "What evidence is still missing?"},
        headers=signed_in,
    )
    assert follow.status_code == 202
    assert follow.json()["parent_id"] == str(identifier)
    assert len(client.get(f"/api/investigations/{follow.json()['id']}/messages").json()) == 1
    assert client.post(endpoint + "/retry", headers=signed_in).status_code == 409


def test_stream_replay_order_versions_and_owner_isolation(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    run_graph(session_factory, identifier, agent_settings, FixtureProvider(), saver)
    base = f"/api/investigations/{identifier}"
    events = client.get(base + "/events").json()
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert all(event["schema_version"] == 1 for event in events)
    assert any(event["type"] == "message.delta" for event in events)
    last = events[-3]["sequence"]
    response = client.get(base + "/stream", headers={"Last-Event-ID": str(last)})
    replay = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: {") and '"sequence"' in line
    ]
    assert [item["sequence"] for item in replay] == [last + 1, last + 2]
    assert "event: stream.closed" in response.text
    assert client.get(base + "/stream", headers={"Last-Event-ID": "bad"}).status_code == 400
    assert client.get(base + "/stream?after=99999").status_code == 409
    assert client.get(base + "/evidence?limit=2").status_code == 200
    assert len(client.get(base + "/evidence?limit=2").json()) == 2
    client.post("/api/auth/logout", headers=signed_in)
    login = client.post(
        "/api/auth/login",
        json={"email": "beta@example.com", "password": "test-password"},
        headers={"Origin": signed_in["Origin"]},
    ).json()
    beta = {"Origin": signed_in["Origin"], "X-CSRF-Token": login["csrf_token"]}
    for suffix in ("/stream", "/evidence", "/messages", "/controls"):
        assert client.get(base + suffix).status_code == 404
    assert client.post(base + "/cancel", headers=beta).status_code == 404


@pytest.mark.parametrize(
    "text", ['A quote: "hello" and newline\nnext', "Unicode: 世界", "Slash: \\ and emoji: 🧭"]
)
def test_public_draft_parser_handles_fragmented_json_strings(text):
    payload = json.dumps({"diagnosis": text, "private_reasoning": "never display"})
    for index in range(len(payload)):
        assert text.startswith(diagnosis_prefix(payload[:index]))
    assert diagnosis_prefix(payload) == text


def test_cancel_during_model_stream_preserves_cancelled_outcome(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    base = FixtureProvider(recommendation="propose_rollback")

    async def cancel_transport(**kwargs):
        result = await base(**kwargs)
        if not kwargs.get("stream"):
            return result

        async def chunks():
            async for chunk in result:
                yield chunk
                response = client.post(
                    f"/api/investigations/{identifier}/cancel", headers=signed_in
                )
                assert response.status_code == 200

        return chunks()

    run_graph(session_factory, identifier, agent_settings, cancel_transport, saver)
    assert client.get(f"/api/investigations/{identifier}").json()["status"] == "cancelled"
    assert not client.get(f"/api/investigations/{identifier}/controls").json()["actions"]


@pytest.mark.parametrize("cancel_after_action", [False, True])
def test_action_restart_or_cancellation_does_not_repeat_simulation(
    client,
    signed_in,
    seeded,
    session_factory,
    saver,
    agent_settings,
    monkeypatch,
    cancel_after_action,
):
    from app.agent import graph

    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    provider = FixtureProvider(recommendation="propose_rollback")
    run_graph(session_factory, identifier, agent_settings, provider, saver)
    assert (
        decision(client, signed_in, identifier, approval_for(client, identifier)).status_code == 200
    )
    verify = graph.verify_simulation
    monkeypatch.setattr(
        graph, "verify_simulation", lambda *args: (_ for _ in ()).throw(SimulatedWorkerLoss())
    )
    with pytest.raises(SimulatedWorkerLoss):
        run_graph(session_factory, identifier, agent_settings, provider, saver)
    monkeypatch.setattr(graph, "verify_simulation", verify)
    if cancel_after_action:
        response = client.post(f"/api/investigations/{identifier}/cancel", headers=signed_in)
        assert "after a simulated action" in response.json()["result"]
        assert not run_graph(session_factory, identifier, agent_settings, provider, saver)
    else:
        run_graph(session_factory, identifier, agent_settings, provider, saver)
    actions = client.get(f"/api/investigations/{identifier}/controls").json()["actions"]
    assert len(actions) == 1
    assert bool(actions[0]["verification"]) is not cancel_after_action
    assert len(provider.calls) == 2


def test_outbox_recovers_failed_and_stale_handoffs(
    client, signed_in, seeded, session_factory, agent_settings, monkeypatch
):
    from app.workers import tasks

    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    monkeypatch.setattr(tasks, "SessionLocal", session_factory)

    def unavailable(**kwargs):
        raise ConnectionError("synthetic broker outage")

    monkeypatch.setattr(tasks.run_agent, "apply_async", unavailable)
    with pytest.raises(ConnectionError):
        tasks.dispatch_outbox.run()
    with session_factory() as db:
        assert (
            db.scalar(
                select(OutboxEntry).where(OutboxEntry.investigation_id == identifier)
            ).published_at
            is None
        )
    sent = []
    monkeypatch.setattr(tasks.run_agent, "apply_async", lambda **kwargs: sent.append(kwargs))
    tasks.dispatch_outbox.run()
    assert len(sent) == 1
    with session_factory.begin() as db:
        entry = db.scalar(select(OutboxEntry).where(OutboxEntry.investigation_id == identifier))
        entry.published_at = utcnow() - timedelta(seconds=60)
    tasks.dispatch_outbox.run()
    assert len(sent) == 2
    with session_factory.begin() as db:
        db.get(Investigation, identifier).status = "awaiting_approval"
        entry = db.scalar(select(OutboxEntry).where(OutboxEntry.investigation_id == identifier))
        entry.published_at = None
    tasks.dispatch_outbox.run()
    assert len(sent) == 2


def test_cancel_after_tool_read_prevents_events_after_terminal(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    from app.agent.store import RunStore

    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    save = RunStore.save_tool

    def cancel_before_save(store, *args, **kwargs):
        response = client.post(f"/api/investigations/{identifier}/cancel", headers=signed_in)
        assert response.status_code == 200
        return save(store, *args, **kwargs)

    monkeypatch.setattr(RunStore, "save_tool", cancel_before_save)
    provider = FixtureProvider()
    run_graph(session_factory, identifier, agent_settings, provider, saver)
    events = client.get(f"/api/investigations/{identifier}/events").json()
    assert events[-1]["type"] == "investigation.cancelled"
    assert not provider.calls
    assert client.get(f"/api/investigations/{identifier}/evidence").json() == []
