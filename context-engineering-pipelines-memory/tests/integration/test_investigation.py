from pathlib import Path

import pytest
from pydantic import ValidationError

from context_engineering.config import Settings
from context_engineering.contracts import InvestigationInput, TaskIdentity
from context_engineering.investigation.service import load_scenario, run_incident_service
from context_engineering.graph.nodes import InvestigationError
from context_engineering.llm.deepseek import StructuredOutputError
from context_engineering.tools.diagnostics import Diagnostics, ToolDispatchError
from tests.fixtures.chat import FixtureModel
from tests.fixtures.investigation_runtime_test import prepare_runtime

ROOT = Path(__file__).resolve().parents[2]


def request(mode="start"):
    return InvestigationInput(
        mode=mode, identity=TaskIdentity(owner_id="owner_1", project_id="project_1", thread_id="thread_1", task_id="task_1"),
        **({"request_id": "request_1", "request": "Investigate checkout timeouts"} if mode == "start" else {}),
    )


def runtime(model, **overrides):
    settings = Settings(_env_file=None, prompt_dir=ROOT / "prompts", **overrides)
    return prepare_runtime(settings, adapter=model)


@pytest.mark.parametrize("scenario,active,timeouts", [("leaky", 2, 1), ("healthy", 0, 0)])
def test_real_http_diagnostics_and_fixture_workflow(scenario, active, timeouts):
    model = FixtureModel(scenario)
    instance = runtime(model)
    with run_incident_service(load_scenario(scenario)) as server:
        tools = Diagnostics(server.base_url)
        observation = tools.execute("read_connections", {})
        assert observation["active_connections"] == active
        assert observation["timed_out_requests"] == timeouts
        assert len(tools.execute("read_logs", {"limit": 1})["entries"]) == 1
        result = instance.run(request(), tools)
        assert tools.execute("read_connections", {}) == observation  # Investigation did not mutate the service.
    assert result["status"] == "completed"
    assert set(result["successful_tools"]) == tools.REQUIRED
    assert result["report"].identity == request().identity
    assert result["report"].outcome != "resolved"
    assert all(item.verification_status == "candidate" for item in result["extraction"].candidates)
    assert result["events"][0].event_id == "request_1"
    assert [event.sequence for event in result["events"]] == list(range(1, len(result["events"]) + 1))
    assert len({event.event_id for event in result["events"]}) == len(result["events"])
    assert result["prompt_references"]["incident_agent"].version == "0.3.0"
    assert [call.purpose for call in model.calls] == ["investigation", "investigation", "report", "extraction"]
    assert all(call.backend == "fixture" for call in model.calls)


def test_unknown_tools_and_arguments_cannot_dispatch():
    tools = Diagnostics("http://127.0.0.1:1")
    with pytest.raises(ToolDispatchError):
        tools.execute("restart_production", {})
    with pytest.raises(ValidationError):
        tools.execute("read_configuration", {"url": "https://example.invalid"})
    with pytest.raises(ValidationError):
        tools.execute("read_logs", {"limit": 51})
    with pytest.raises(ValueError):
        Diagnostics("https://example.com")


def test_in_memory_runtime_rejects_resume():
    model = FixtureModel("leaky")
    with pytest.raises(NotImplementedError, match="cannot resume"):
        runtime(model).run(request("resume"), Diagnostics("http://127.0.0.1:1"))
    assert not model.calls


def test_custom_constraints_reach_the_first_model_call():
    model = FixtureModel("healthy")
    scenario = load_scenario("healthy")
    with run_incident_service(scenario) as server:
        runtime(model).run(request(), Diagnostics(server.base_url), constraints=["Do not restart checkout"])
    assert "Do not restart checkout" in model.seen_messages[0][-1].content


def test_tool_loop_is_bounded():
    model = FixtureModel("leaky")
    model.repeat_calls = True
    scenario = load_scenario("leaky")
    with run_incident_service(scenario) as server:
        with pytest.raises(InvestigationError, match="round limit"):
            runtime(model, max_tool_rounds=2).run(request(), Diagnostics(server.base_url))
    assert len(model.calls) == 2


@pytest.mark.parametrize("failure", ["invented_source", "changed_identity", "false_resolution", "self_verification"])
def test_invalid_evidence_and_model_promotion_are_rejected(failure):
    model = FixtureModel("leaky")
    if failure == "invented_source":
        model.data["report"]["findings"][0]["sources"] = [{"kind": "event", "source_id": "invented"}]
    elif failure == "changed_identity":
        model.data["report"]["identity"] = {"owner_id": "other", "project_id": "other", "thread_id": "other", "task_id": "other"}
    elif failure == "false_resolution":
        model.data["report"]["outcome"] = "resolved"
    else:
        model.data["extraction"]["candidates"][0]["verification_status"] = "verified"
    scenario = load_scenario("leaky")
    with run_incident_service(scenario) as server:
        with pytest.raises(StructuredOutputError):
            runtime(model).run(request(), Diagnostics(server.base_url))
    failing_purpose = "extraction" if failure == "self_verification" else "report"
    assert sum(call.purpose == failing_purpose for call in model.calls) == 2
