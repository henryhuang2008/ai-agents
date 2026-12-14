"""Assembled Python application, real temporary RAG/SQLite and offline providers."""

import importlib.util
import json
import os
import subprocess
import sys
from shutil import copytree
from zoneinfo import ZoneInfo

import httpx
import pytest

from react_support.agent import prompts
from react_support.agent.state import ModelTrace, SessionResponse, ToolTrace
from react_support.app import create_app
from react_support.config import PROJECT_ROOT, ConfigurationError, Settings
from react_support.llm.gateway import create_gateway
from react_support.llm.schemas import ChatResult
from react_support.rag.documents import load_policy_corpus, split_policy_corpus
from react_support.rag.schemas import ChunkingConfig
from react_support.services.clock import BusinessClock, FixedClock
from react_support.services.errors import ServiceError
from react_support.services.repositories import StockRecord, load_fixture_repositories
from react_support.services.transactions import StateStore
from react_support.tools.schemas import ToolResult
from tests.support.fakes import FakeGateway, ScriptedClient


@pytest.fixture
def assembly(settings_factory, tmp_path, instant):
    copytree(PROJECT_ROOT / "data/policies", tmp_path / "policies")
    settings = settings_factory(
        policy_source_dir=tmp_path / "policies",
    )
    clock = BusinessClock(FixedClock(instant), ZoneInfo("Asia/Shanghai"))
    return settings, clock


def text(value):
    return ChatResult(text=value, provider="deepseek", model="offline-model")


def app_for(assembly, responses=(), **overrides):
    settings, clock = assembly
    gateway = FakeGateway(responses)
    app = create_app(settings, clock=clock, gateway=gateway, **overrides)
    return app, gateway


def offer_messages(settings):
    identifier = next(
        chunk.chunk_id
        for chunk in split_policy_corpus(
            load_policy_corpus(settings.policy_source_dir),
            ChunkingConfig(
                chunk_size=settings.policy_chunk_size,
                chunk_overlap=settings.policy_chunk_overlap,
            ),
        )
        if chunk.section_key == "defective-audio@2#defective-audio-window"
    )
    return [
        text('Action: get_order\nAction Input: {"order_id":"ORD-1001"}'),
        text(
            'Action: get_return_policy\nAction Input: {"order_id":"ORD-1001",'
            '"item_id":"ITEM-1001-1","question":"Defective audio replacement window?"}'
        ),
        text('Action: check_inventory\nAction Input: {"product_id":"HP-001"}'),
        text('Action: estimate_delivery\nAction Input: {"product_id":"HP-001","region":"CN"}'),
        text(
            f"Final Answer: The defective policy describes replacement [{identifier}].\n\n"
            + prompts.OFFER
        ),
    ]


def test_public_factory_and_session_cover_offer_restart_confirmation_and_idempotency(assembly):
    settings, clock = assembly
    app, gateway = app_for(assembly, offer_messages(settings))
    session = app.create_session(customer_id="CUST-001")
    assert (
        app.create_session(customer_id="CUST-001", session_id=session.state.session_id) is session
    )
    response = session.handle_message("Order ORD-1001 arrived defective. Can I replace it?")
    assert response.status == "answered" and response.pending_proposal is not None
    proposal = response.pending_proposal
    assert response.replacement is None
    assert app.store.get_inventory("HP-001").available_quantity == 12
    assert len(gateway.calls) == 5
    restarted, restarted_gateway = app_for(assembly)
    resumed = restarted.create_session(customer_id="CUST-001", session_id=session.state.session_id)
    assert resumed.state.pending_proposal == proposal and not resumed.state.messages
    created = resumed.handle_message(f"confirm {proposal.proposal_id}")
    assert created.status == "answered" and created.replacement.simulated
    assert restarted.store.get_inventory("HP-001").available_quantity == 11
    assert app.repositories.inventory.get_inventory("HP-001").available_quantity == 11
    assert (
        resumed.handle_message(f"confirm {proposal.proposal_id}").replacement == created.replacement
    )
    assert not restarted_gateway.calls


def test_session_identity_is_checked_in_memory_and_after_restart(assembly):
    app, _ = app_for(assembly)
    session = app.create_session(customer_id="CUST-001")
    with pytest.raises(ServiceError):
        app.create_session(customer_id="CUST-002", session_id=session.state.session_id)
    restarted, _ = app_for(assembly)
    with pytest.raises(ServiceError):
        restarted.create_session(customer_id="CUST-002", session_id=session.state.session_id)
    assert app.create_session(customer_id="CUST-001").state.session_id != session.state.session_id


@pytest.mark.parametrize("session_id", ["", "  ", 42])
def test_invalid_resume_id_fails_before_session_creation(assembly, session_id):
    app, _ = app_for(assembly)
    with pytest.raises(ValueError):
        app.create_session(customer_id="CUST-001", session_id=session_id)
    with app.store.connection() as db:
        assert db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


def test_policy_retrieval_needs_no_embedding_key(assembly):
    settings, clock = assembly
    with pytest.raises(ConfigurationError, match="DEEPSEEK_API_KEY"):
        create_app(settings, clock=clock)
    settings = settings.model_copy(update={"deepseek_api_key": "fake"})
    app = create_app(settings, clock=clock)
    assert app.store


@pytest.mark.parametrize("change", ["missing", "malformed"])
def test_policy_source_preflight_precedes_state_initialization(assembly, change):
    settings, clock = assembly
    if change == "missing":
        settings = settings.model_copy(update={"policy_source_dir": settings.project_root / "absent"})
    else:
        path = next(settings.policy_source_dir.glob("*.md"))
        path.write_text("invalid policy format", encoding="utf-8")
    with pytest.raises(ValueError):
        create_app(settings, clock=clock, gateway=FakeGateway([]))
    assert not settings.state_db_path.exists()


def test_custom_repository_requires_matching_seed_and_can_use_injected_store(assembly):
    settings, clock = assembly
    repositories = load_fixture_repositories(clock=clock)
    with pytest.raises(ValueError, match="initial_stock"):
        app_for(assembly, repositories=repositories)
    app, _ = app_for(
        assembly,
        repositories=repositories,
        initial_stock=[StockRecord(product_id="HP-001", available_quantity=2)],
    )
    assert app.store.get_inventory("HP-001").available_quantity == 2
    store = StateStore(settings.project_root / "custom.sqlite3", clock=clock)
    store.initialize([StockRecord(product_id="HP-001", available_quantity=7)])
    injected, _ = app_for(assembly, repositories=repositories, store=store)
    assert injected.store is store and injected.repositories.inventory is store
    assert store.get_inventory("HP-001").available_quantity == 7


@pytest.mark.parametrize(
    "status, code, expected",
    [
        (401, "invalid_api_key", "authentication"),
        (404, "model_not_found", "invalid_model"),
        (429, "rate_limit_exceeded", "rate_limit"),
        (408, "timeout", "timeout"),
    ],
)
def test_provider_failures_are_actionable_without_tracing_or_secret_payloads(
    assembly, status, code, expected
):
    settings, clock = assembly
    settings = Settings(
        _env_file=None,
        **{
            **settings.model_dump(),
            "llm_provider": "deepseek",
            "deepseek_api_key": "fake-test-key",
            "deepseek_model": "fake-model",
            "llm_max_retries": 0,
        },
    )
    request = httpx.Request("POST", "https://offline.example/chat")
    response = httpx.Response(status, request=request, json={"error": {"code": code}})
    failure = httpx.HTTPStatusError("private-provider-body", request=request, response=response)
    failure.code = code
    gateway = create_gateway(settings, client_factory=lambda **_: ScriptedClient([failure]))
    app = create_app(settings, clock=clock, gateway=gateway)
    result = app.create_session(customer_id="CUST-001").handle_message("Help with my order.")
    assert result.error.code == expected and not result.model_trace
    assert "private-provider-body" not in result.model_dump_json()
    assert "fake-test-key" not in result.model_dump_json()


@pytest.fixture
def script():
    spec = importlib.util.spec_from_file_location("support_run_test", PROJECT_ROOT / "run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_script_default_is_one_turn_and_stops_at_proposal(assembly, script, monkeypatch, capsys):
    settings, _, _ = assembly
    app, gateway = app_for(assembly, offer_messages(settings))
    monkeypatch.setattr(script, "load_settings", lambda: settings)
    monkeypatch.setattr(script, "create_app", lambda _: app)
    monkeypatch.setattr(script, "SHOW_TRACE", False)
    assert len(script.CUSTOMER_MESSAGES) == 1 and script.RESUME_SESSION_ID is None
    script.main()
    output = capsys.readouterr().out
    assert "confirm PROP-" in output and "Status: answered" in output
    assert len(gateway.calls) == 5
    assert "Trace summary" not in output
    with app.store.connection() as db:
        assert db.execute("SELECT COUNT(*) FROM confirmations").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM replacements").fetchone()[0] == 0


def test_script_explicit_resume_reply_and_trace_summary(assembly, script, monkeypatch, capsys):
    settings, _, _ = assembly
    app, gateway = app_for(assembly, offer_messages(settings))
    session = app.create_session(customer_id="CUST-001")
    proposal = session.handle_message("Order ORD-1001 defective headphones.").pending_proposal
    monkeypatch.setattr(script, "load_settings", lambda: settings)
    monkeypatch.setattr(script, "create_app", lambda _: app)
    monkeypatch.setattr(script, "RESUME_SESSION_ID", session.state.session_id)
    monkeypatch.setattr(script, "CUSTOMER_MESSAGES", [f"confirm {proposal.proposal_id}"])
    monkeypatch.setattr(script, "SHOW_TRACE", True)
    script.main()
    output = capsys.readouterr().out
    assert "SIM-REPL-" in output and "Trace summary" in output
    assert len(gateway.calls) == 5 and app.store.get_inventory("HP-001").available_quantity == 11


def test_trace_printing_omits_tool_payloads_and_arguments(script, capsys):
    response = SessionResponse(
        answer="Safe answer",
        tool_trace=(
            ToolTrace(
                tool_name="get_order",
                arguments={"order_id": "private-argument"},
                observation=ToolResult.success({"text": "private-observation"}),
            ),
        ),
        model_trace=(ModelTrace(provider="deepseek", model="offline", duration_ms=10),),
    )
    script.print_response(response, show_trace=True)
    output = capsys.readouterr().out
    assert "get_order" in output and "private-argument" not in output
    assert "private-observation" not in output


def test_script_validation_failure_lists_fields_without_secret_inputs(script, monkeypatch, capsys):
    def invalid_settings():
        return Settings(
            _env_file=None, llm_provider="private-invalid-value", deepseek_api_key="private-test-key"
        )

    monkeypatch.setattr(script, "load_settings", invalid_settings)
    with pytest.raises(SystemExit) as failure:
        script.main()
    assert failure.value.code == 1
    output = capsys.readouterr().out
    assert "llm_provider" in output and "private-" not in output


def test_foreign_cwd_imports_are_passive_and_scripts_use_project_paths(tmp_path):
    # A fresh interpreter must enforce import safety before any application import.
    source = """
import importlib.util
import sys
from pathlib import Path
root = Path(sys.argv[1])
def audit(event, args):
    if event == "open":
        name, mode, flags = args
        if str(name).endswith(".env"):
            raise AssertionError("Unexpected .env access")
        if isinstance(flags, int) and flags & (1 | 2 | 64 | 512 | 1024):
            raise AssertionError("Unexpected file write")
    if event.startswith("socket.connect") or event == "sqlite3.connect":
        raise AssertionError("Unexpected connection")
sys.addaudithook(audit)
from react_support.app import create_app
from react_support.config import Settings
for name in ("run", "evaluate"):
    spec = importlib.util.spec_from_file_location(name, root / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
settings = Settings(_env_file=None)
assert settings.state_db_path == root / ".local/state.sqlite3"
assert not any(name.startswith(("openai", "chromadb")) for name in sys.modules)
print("passive imports passed")
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", source, str(PROJECT_ROOT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "passive imports passed"


def test_foreign_cwd_runs_script_through_real_settings_loader(tmp_path):
    (tmp_path / ".env").write_text("DEEPSEEK_API_KEY=\n", encoding="utf-8")
    source = """
import importlib.util
from pathlib import Path
import sys
from react_support.app import create_app
from react_support.config import load_settings
from react_support.llm.schemas import ChatResult
from tests.support.fakes import FakeGateway
from react_support.services.clock import BusinessClock, FixedClock
from datetime import datetime, UTC
root = Path(sys.argv[1])
settings = load_settings(root)
gateway = FakeGateway([ChatResult(
    text="Final Answer: What is your order ID?", provider="deepseek", model="offline"
)])
clock = BusinessClock(FixedClock(datetime(2026,12,7,tzinfo=UTC)),settings.timezone)
app = create_app(settings, gateway=gateway, clock=clock)
spec = importlib.util.spec_from_file_location("run_example", Path(sys.argv[2]) / "run.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
script.load_settings = lambda: settings
script.create_app = lambda _: app
script.main()
assert len(gateway.calls) == 1
assert settings.state_db_path == root / ".local/state.sqlite3"
"""
    # Copy only synthetic inputs; no user credentials or production state.
    copytree(PROJECT_ROOT / "data/policies", tmp_path / "data/policies")
    (tmp_path / ".env").write_text("LLM_PROVIDER=deepseek\n", encoding="utf-8")
    environment = {
        key: value for key, value in os.environ.items() if key.lower() not in Settings.model_fields
    }
    environment["PYTHONPATH"] = str(PROJECT_ROOT)  # Test doubles, not an application requirement.
    result = subprocess.run(
        [sys.executable, "-B", "-c", source, str(tmp_path), str(PROJECT_ROOT)],
        cwd=PROJECT_ROOT / "docs",
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_vscode_launches_use_plain_scripts_without_arguments():
    if (
        not (PROJECT_ROOT / ".vscode/launch.json").exists()
        or not (PROJECT_ROOT / ".vscode/settings.json").exists()
    ):
        pytest.skip("Optional shared VS Code launch/settings files are absent.")
    launches = json.loads((PROJECT_ROOT / ".vscode/launch.json").read_text())
    assert {entry["program"].split("/")[-1] for entry in launches["configurations"]} == {
        "run.py",
        "evaluate.py",
    }
    assert all(not entry.get("args") for entry in launches["configurations"])
    settings = json.loads((PROJECT_ROOT / ".vscode/settings.json").read_text())
    assert settings["python.defaultInterpreterPath"] == "${workspaceFolder}/.venv"
