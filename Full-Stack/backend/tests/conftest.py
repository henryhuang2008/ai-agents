import os
import uuid

os.environ["APP_ENV"] = "test"
os.environ["APP_SECRET_KEY"] = "test-secret-that-is-at-least-thirty-two-characters"
os.environ["DATABASE_URL"] = "sqlite+pysqlite://"
os.environ["FRONTEND_ORIGIN"] = "http://localhost:5173"
os.environ["DEEPSEEK_API_KEY"] = ""
os.environ["LANGSMITH_API_KEY"] = ""
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGSMITH_WORKSPACE_ID"] = ""
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["LANGCHAIN_API_KEY"] = ""

import httpx
import pytest
import requests
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.security import PASSWORD_HASH
from app.main import app
from db.models import Base, User
from db.session import get_db


@pytest.fixture(autouse=True)
def prohibit_external_http(monkeypatch):
    attempted = []

    def denied(*args, **kwargs):
        attempted.append("sync")
        raise AssertionError("Checks must not send external HTTP requests")

    async def denied_async(*args, **kwargs):
        attempted.append("async")
        raise AssertionError("Checks must not send external HTTP requests")

    monkeypatch.setattr(requests.Session, "send", denied)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", denied)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", denied_async)
    yield
    assert not attempted, "An external HTTP request was attempted during an offline check"


@pytest.fixture
def session_factory():
    postgres_url = os.environ.get("TEST_POSTGRES_URL")
    schema = f"test_stage2_{uuid.uuid4().hex}"
    if postgres_url:
        root_engine = create_engine(
            postgres_url, hide_parameters=True, connect_args={"connect_timeout": 5}
        )
        with root_engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        engine = root_engine.execution_options(schema_translate_map={None: schema})
    else:
        root_engine = create_engine(
            "sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        engine = root_engine
        with engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory.begin() as db:
        for email in ("alpha@example.com", "beta@example.com"):
            db.add(User(email=email, password_hash=PASSWORD_HASH.hash("test-password")))
    try:
        yield factory
    finally:
        if postgres_url:
            assert schema.startswith("test_stage2_") and len(schema) == 44
            with root_engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
        root_engine.dispose()


@pytest.fixture
def client(session_factory):
    def override_db():
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as instance:
        yield instance
    app.dependency_overrides.clear()


@pytest.fixture
def signed_in(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "alpha@example.com", "password": "test-password"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200
    return {"Origin": "http://localhost:5173", "X-CSRF-Token": response.json()["csrf_token"]}
