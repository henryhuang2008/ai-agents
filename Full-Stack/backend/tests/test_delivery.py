import subprocess
import sys

import pytest
from sqlalchemy import select

from app.core.config import ROOT, get_settings
from app.core.security import PASSWORD_HASH
from db.models import User


def test_generated_environment_is_private_blank_and_never_overwritten(tmp_path):
    target = tmp_path / ".env"
    command = [
        sys.executable,
        str(ROOT / "backend/scripts/init_env.py"),
        "--output",
        str(target),
        "--postgres-port",
        "15432",
        "--frontend-port",
        "15173",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    original = target.read_bytes()
    values = {
        key: value
        for line in original.decode().splitlines()
        if line and not line.startswith("#") and "=" in line
        for key, value in [line.split("=", 1)]
    }
    assert not values["DEEPSEEK_API_KEY"] and not values["LANGSMITH_API_KEY"]
    assert values["LANGSMITH_TRACING"] == "false"
    assert values["FRONTEND_ORIGIN"] == "http://localhost:15173"
    assert ":15432/" in values["DATABASE_URL"] and len(values["APP_SECRET_KEY"]) >= 32
    assert (
        values["APP_SECRET_KEY"] not in result.stdout
        and values["POSTGRES_PASSWORD"] not in result.stdout
    )
    subprocess.run(command, capture_output=True, text=True, check=True)
    assert target.read_bytes() == original


def test_explicit_account_provisioning_preserves_existing_accounts(
    session_factory, monkeypatch, capsys
):
    from db import create_user

    monkeypatch.setattr(create_user, "SessionLocal", session_factory)
    monkeypatch.setattr(sys, "argv", ["create_user", "--email", "operator@example.com"])
    monkeypatch.setattr(create_user.getpass, "getpass", lambda *args: "a-strong-test-password")
    create_user.main()
    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == "operator@example.com"))
        stored = user.password_hash
        assert PASSWORD_HASH.verify("a-strong-test-password", stored)
    with pytest.raises(SystemExit, match="not changed"):
        create_user.main()
    assert "a-strong-test-password" not in capsys.readouterr().out
    with session_factory() as db:
        assert (
            db.scalar(select(User).where(User.email == "operator@example.com")).password_hash
            == stored
        )


def test_cookie_security_flags_and_request_headers(client, monkeypatch):
    from app.api.routes import auth

    monkeypatch.setattr(
        auth, "get_settings", lambda: get_settings().model_copy(update={"cookie_secure": True})
    )
    response = client.post(
        "/api/auth/login",
        json={"email": "alpha@example.com", "password": "test-password"},
        headers={"Origin": get_settings().frontend_origin},
    )
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "no-referrer"


def test_fresh_stack_runs_verification_on_host_and_preserves_isolation(tmp_path, monkeypatch):
    import json

    from tests.runners import fresh_stack

    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        if "--output" in command:
            destination = tmp_path / ".local" / "verification"
            destination.mkdir(parents=True)
            config = command[command.index("--output") + 1]
            from pathlib import Path

            Path(config).write_text(
                "DEEPSEEK_API_KEY=\nLANGSMITH_TRACING=false\n"
                "FRONTEND_ORIGIN=http://localhost:15173\nAPI_PORT=18000\n",
                encoding="utf-8",
            )
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(fresh_stack, "ROOT", tmp_path)
    monkeypatch.setattr(fresh_stack.subprocess, "run", fake_run)
    monkeypatch.setattr(sys, "argv", ["fresh_stack", "--reuse-images"])
    fresh_stack.main()
    host_checks = {
        command[2]: kwargs for command, kwargs in calls if command[:2] == [sys.executable, "-m"]
    }
    assert set(host_checks) == {
        "tests.smoke.data",
        "tests.smoke.api",
        "tests.runners.migrations",
    }
    for kwargs in host_checks.values():
        assert kwargs["cwd"] == tmp_path / "backend"
        assert kwargs["env"]["API_PORT"] == "18000"
        assert kwargs["env"]["DEEPSEEK_API_KEY"] == ""
    container_commands = [command for command, _ in calls if command[0] == "docker"]
    assert any("db.seed" in command for command in container_commands)
    assert any("ingest.runbooks" in command for command in container_commands)
    assert all(
        not any(part.startswith("tests.") for part in command) for command in container_commands
    )
    assert container_commands[-1][-3:] == ["down", "--volumes", "--remove-orphans"]
    result = json.loads(next((tmp_path / ".local/verification").glob("*.json")).read_text())
    assert result["status"] == "passed" and result["isolated_volumes_removed"]
