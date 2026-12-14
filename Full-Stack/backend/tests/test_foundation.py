import uuid
from datetime import timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.core.config import Settings
from app.workers import tasks
from db.models import Investigation, InvestigationEvent, OutboxEntry, UserSession, utcnow


def create_investigation(client, headers):
    return client.post(
        "/api/investigations",
        json={"prompt": "Investigate checkout errors after the deployment."},
        headers=headers,
    )


def test_authentication_csrf_and_error_redaction(client, signed_in):
    assert client.get("/api/auth/me").json()["email"] == "alpha@example.com"
    cookie = client.cookies.get("incident_session")
    assert cookie
    assert create_investigation(client, {}).status_code == 403
    assert (
        create_investigation(
            client, {**signed_in, "Origin": "https://attacker.example"}
        ).status_code
        == 403
    )
    response = client.post(
        "/api/auth/login",
        json={"email": "bad-email", "password": "never-echo-this-secret"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 422
    assert "never-echo-this-secret" not in response.text
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]
    assert response.headers["Cache-Control"] == "no-store"
    assert client.post("/api/auth/logout", headers=signed_in).status_code == 204
    client.cookies.set("incident_session", cookie)
    assert client.get("/api/auth/me").status_code == 401


def test_investigation_ownership(client, signed_in):
    response = create_investigation(client, signed_in)
    assert response.status_code == 202
    investigation_id = response.json()["id"]
    assert len(client.get("/api/investigations").json()) == 1
    assert client.get(f"/api/investigations/{investigation_id}").status_code == 200
    client.post("/api/auth/logout", headers=signed_in)
    client.post(
        "/api/auth/login",
        json={"email": "beta@example.com", "password": "test-password"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert client.get("/api/investigations").json() == []
    assert client.get(f"/api/investigations/{investigation_id}").status_code == 404
    assert client.get(f"/api/investigations/{investigation_id}/events").status_code == 404


def test_mode_filter_applies_before_history_pagination(client, signed_in, session_factory):
    diagnostic = create_investigation(client, signed_in).json()
    with session_factory.begin() as db:
        owner = db.get(Investigation, uuid.UUID(diagnostic["id"])).owner_id
        for index in range(3):
            db.add(
                Investigation(
                    owner_id=owner,
                    prompt=f"Saved AI investigation {index}",
                    mode="agent",
                    status="completed",
                )
            )
    assert len(client.get("/api/investigations").json()) == 4
    assert len(client.get("/api/investigations?mode=foundation").json()) == 1
    page = client.get("/api/investigations?mode=agent&limit=2&offset=2").json()
    assert len(page) == 1 and page[0]["mode"] == "agent"
    assert client.get("/api/investigations?mode=invalid").status_code == 422


def test_stub_persistence_and_duplicate_delivery(client, signed_in, session_factory):
    investigation_id = uuid.UUID(create_investigation(client, signed_in).json()["id"])
    with session_factory.begin() as db:
        assert tasks.execute_stub(db, investigation_id)
    with session_factory.begin() as db:
        assert not tasks.execute_stub(db, investigation_id)
    record = client.get(f"/api/investigations/{investigation_id}").json()
    assert record["status"] == "completed"
    assert "not an AI diagnosis" in record["result"]
    events = client.get(f"/api/investigations/{investigation_id}/events").json()
    assert [e["sequence"] for e in events] == [1, 2, 3]
    assert len(client.get(f"/api/investigations/{investigation_id}/events?after=2").json()) == 1
    # Creating a new client is equivalent to reopening: the result is in the DB, not local state.
    assert client.get("/api/investigations").json()[0]["result"] == record["result"]


def test_stub_transaction_rolls_back_safely(client, signed_in, session_factory):
    investigation_id = uuid.UUID(create_investigation(client, signed_in).json()["id"])
    with pytest.raises(RuntimeError), session_factory.begin() as db:
        tasks.execute_stub(db, investigation_id)
        raise RuntimeError("Simulated worker interruption")
    with session_factory.begin() as db:
        assert db.get(Investigation, investigation_id).status == "queued"
        assert tasks.execute_stub(db, investigation_id)
    assert len(client.get(f"/api/investigations/{investigation_id}/events").json()) == 3


def test_outbox_survives_broker_failure(client, signed_in, session_factory, monkeypatch):
    create_investigation(client, signed_in)
    monkeypatch.setattr(tasks, "SessionLocal", session_factory)

    def fail_publish(**kwargs):
        raise RuntimeError("Broker unavailable")

    monkeypatch.setattr(tasks.run_stub, "apply_async", fail_publish)
    with pytest.raises(RuntimeError):
        tasks.dispatch_outbox.run()
    with session_factory() as db:
        assert db.scalar(select(OutboxEntry)).published_at is None
    published = []
    monkeypatch.setattr(tasks.run_stub, "apply_async", lambda **kwargs: published.append(kwargs))
    tasks.dispatch_outbox.run()
    tasks.dispatch_outbox.run()
    assert len(published) == 1
    with session_factory() as db:
        assert db.scalar(select(OutboxEntry)).published_at is not None


def test_invalid_prompt_creates_no_work(client, signed_in, session_factory):
    response = client.post("/api/investigations", json={"prompt": " " * 12}, headers=signed_in)
    assert response.status_code == 422
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Investigation)) == 0
        assert db.scalar(select(func.count()).select_from(InvestigationEvent)) == 0
        assert db.scalar(select(func.count()).select_from(OutboxEntry)) == 0


def test_session_expiration(client, signed_in, session_factory):
    with session_factory.begin() as db:
        db.scalar(select(UserSession)).expires_at = utcnow() - timedelta(seconds=1)
    assert client.get("/api/auth/me").status_code == 401


def test_health_and_unauthenticated_access(client):
    assert client.get("/api/health/live").json() == {"status": "ok"}
    assert client.get("/api/investigations").status_code == 401
    assert client.get(f"/api/investigations/{uuid.uuid4()}/events").status_code == 401


def test_settings_hide_secrets_and_validate_production():
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None, app_secret_key="sensitive-short-value")
    assert "sensitive-short-value" not in str(exc.value)
    with pytest.raises(ValidationError, match="Production requires"):
        Settings(_env_file=None, app_env="production", cookie_secure=False)
