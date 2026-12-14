import asyncio
import json
import logging
import uuid
from types import SimpleNamespace

import pytest
from langchain_core.runnables import RunnableLambda
from langsmith import Client
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, select

from app.agent.runner import execute_agent
from app.api.routes.streaming import stream_events
from app.core.config import Settings, get_settings
from app.core.logging import JsonFormatter
from app.core.tracing import trace_run
from db.models import ActionExecution, Investigation, User, UserSession
from tests import test_agent as agent_fixtures
from tests.test_agent import FixtureProvider, create_run

agent_settings = agent_fixtures.agent_settings
seeded = agent_fixtures.seeded
saver = agent_fixtures.saver


def test_oversized_declared_and_chunked_bodies_are_rejected(client, signed_in):
    maximum = get_settings().max_request_bytes
    response = client.post("/api/investigations", content="x" * (maximum + 1), headers=signed_in)
    assert response.status_code == 413
    assert response.headers["X-Request-ID"]
    response = client.post(
        "/api/investigations", content=iter([b"x" * maximum, b"x"]), headers=signed_in
    )
    assert response.status_code == 413


def test_login_quota_is_shared_and_failed_attempts_count(client, monkeypatch):
    from datetime import UTC, datetime

    from app.api.routes import auth
    from app.core import limits

    monkeypatch.setattr(limits, "utcnow", lambda: datetime(2026, 12, 4, 9, 0, tzinfo=UTC))

    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: get_settings().model_copy(update={"login_requests_per_minute": 2}),
    )
    for _ in range(2):
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "alpha@example.com", "password": "wrong"},
                headers={"Origin": get_settings().frontend_origin},
            ).status_code
            == 401
        )
    response = client.post(
        "/api/auth/login",
        json={"email": "alpha@example.com", "password": "test-password"},
        headers={"Origin": get_settings().frontend_origin},
    )
    assert response.status_code == 429 and int(response.headers["Retry-After"]) > 0
    assert "wrong" not in response.text


def test_active_run_limit_and_request_correlation(client, signed_in, session_factory):
    for _ in range(get_settings().max_active_investigations):
        response = client.post(
            "/api/investigations",
            json={"prompt": "Check a bounded background task."},
            headers=signed_in,
        )
        assert response.status_code == 202
        assert response.json()["request_id"] == response.headers["X-Request-ID"]
    blocked = client.post(
        "/api/investigations",
        json={"prompt": "Another background task should wait."},
        headers=signed_in,
    )
    assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "5"
    with session_factory() as db:
        assert (
            db.scalar(select(func.count()).select_from(Investigation))
            == get_settings().max_active_investigations
        )


def test_all_owner_scoped_resources_and_mutations_deny_another_user(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    execute_agent(
        session_factory,
        identifier,
        agent_settings,
        transport=FixtureProvider(recommendation="propose_rollback"),
        checkpointer=saver,
    )
    approval = client.get(f"/api/investigations/{identifier}/controls").json()["approvals"][0]
    client.post("/api/auth/logout", headers=signed_in)
    login = client.post(
        "/api/auth/login",
        json={"email": "beta@example.com", "password": "test-password"},
        headers={"Origin": signed_in["Origin"]},
    ).json()
    headers = {"Origin": signed_in["Origin"], "X-CSRF-Token": login["csrf_token"]}
    base = f"/api/investigations/{identifier}"
    for suffix in ("", "/events", "/stream", "/messages", "/controls", "/evidence"):
        assert client.get(base + suffix).status_code == 404
    for suffix, body in [
        ("/cancel", None),
        ("/retry", None),
        ("/messages", {"content": "Unauthorized follow-up question"}),
        ("/escalate", {"reason": "Unauthorized escalation reason"}),
        (
            f"/approvals/{approval['id']}",
            {"decision": "approve", "proposal_hash": approval["proposal_hash"]},
        ),
    ]:
        assert client.post(base + suffix, json=body, headers=headers).status_code == 404


def test_stream_rechecks_revoked_sessions_and_heartbeats(
    client, signed_in, session_factory, monkeypatch
):
    from app.api.routes import streaming

    identifier = uuid.UUID(
        client.post(
            "/api/investigations",
            json={"prompt": "Check saved event streaming."},
            headers=signed_in,
        ).json()["id"]
    )

    async def connected():
        return False

    request = SimpleNamespace(headers={}, is_disconnected=connected)
    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == "alpha@example.com"))
        session = db.scalar(select(UserSession).where(UserSession.user_id == user.id))
        token = session.token_hash
        response = stream_events(identifier, request, after=1, user=user, session=session, db=db)
    clock = iter([0.0, 11.0])

    async def probe():
        iterator = response.body_iterator
        assert "retry:" in await anext(iterator)
        assert "heartbeat" in await anext(iterator)
        with session_factory.begin() as connection:
            connection.delete(connection.get(UserSession, token))
        assert "unauthorized" in await anext(iterator)
        with pytest.raises(StopAsyncIteration):
            await anext(iterator)

    # Patch only the route's heartbeat clock; asyncio itself must retain its real clock.
    monkeypatch.setattr(streaming, "time", SimpleNamespace(monotonic=lambda: next(clock, 11.0)))
    asyncio.run(probe())


def test_tracing_removes_token_events_exceptions_payloads_and_flush_failures(
    agent_settings, monkeypatch
):
    posted, updated, closed = [], [], []
    monkeypatch.setattr(Client, "create_run", lambda self, **kwargs: posted.append(kwargs))
    monkeypatch.setattr(Client, "update_run", lambda self, *args, **kwargs: updated.append(kwargs))
    monkeypatch.setattr(
        Client,
        "flush",
        lambda self, **kwargs: (_ for _ in ()).throw(RuntimeError("export unavailable")),
    )
    monkeypatch.setattr(Client, "close", lambda self, **kwargs: closed.append(kwargs))
    settings = agent_settings.model_copy(
        update={"langsmith_tracing": True, "langsmith_api_key": SecretStr("trace-secret")}
    )

    def failing(value):
        raise RuntimeError("sensitive-incident-body")

    def fixture_client(**kwargs):
        return Client(
            **{
                **kwargs,
                "auto_batch_tracing": False,
                "info": {},
                "api_url": "https://trace.invalid",
            }
        )

    with trace_run(
        settings,
        uuid.uuid4(),
        {"provider": "deepseek", "private": "private-metadata"},
        client_factory=fixture_client,
    ) as config:
        with pytest.raises(RuntimeError):
            RunnableLambda(failing).invoke("sensitive-prompt", config=config)
    serialized = json.dumps([posted, updated], default=str)
    assert posted and updated and closed == [{"timeout": 2}]
    for text in ("sensitive-incident-body", "sensitive-prompt", "private-metadata", "trace-secret"):
        assert text not in serialized
    assert all(
        not row.get("inputs") and not row.get("outputs") and not row.get("events")
        for row in posted + updated
    )


def test_post_action_failure_truthfully_records_existing_simulation(
    client, signed_in, seeded, session_factory, saver, agent_settings, monkeypatch
):
    from app.agent import graph

    identifier = create_run(client, signed_in, agent_settings, monkeypatch)
    provider = FixtureProvider(recommendation="propose_rollback")
    execute_agent(
        session_factory, identifier, agent_settings, transport=provider, checkpointer=saver
    )
    approval = client.get(f"/api/investigations/{identifier}/controls").json()["approvals"][0]
    client.post(
        f"/api/investigations/{identifier}/approvals/{approval['id']}",
        json={"decision": "approve", "proposal_hash": approval["proposal_hash"]},
        headers=signed_in,
    )
    monkeypatch.setattr(
        graph,
        "verify_simulation",
        lambda *args: (_ for _ in ()).throw(RuntimeError("private-error")),
    )
    execute_agent(
        session_factory, identifier, agent_settings, transport=provider, checkpointer=saver
    )
    record = client.get(f"/api/investigations/{identifier}").json()
    assert record["status"] == "failed" and "rollback was recorded" in record["result"]
    assert "No action executed" not in record["result"] and "private-error" not in record["result"]
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(ActionExecution)) == 1


def test_production_configuration_and_log_redaction():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            database_url="sqlite+pysqlite://",
            cookie_secure=True,
            frontend_origin="https://example.com",
        )
    with pytest.raises(ValidationError):
        Settings(_env_file=None, frontend_origin="https://user:password@example.com?secret=value")
    record = logging.LogRecord(
        "test",
        logging.ERROR,
        "",
        0,
        "provider=%s password=secret-word Authorization: Bearer test-token",
        ("fake-api-secret",),
        None,
    )
    rendered = JsonFormatter(("fake-api-secret",)).format(record)
    assert all(
        secret not in rendered for secret in ("fake-api-secret", "secret-word", "test-token")
    )
