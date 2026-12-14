"""Offline clients, isolated settings, and deterministic research traces."""

import json
import os
import socket

import pytest

from plan_and_execute.config import ROLES, Settings
from plan_and_execute.llm.roles import RoleModels
from plan_and_execute.models import Finding, ResearchPlan, ResearchTask, TaskResult
from plan_and_execute.tools.search import FixtureSources

TLS_URL = "https://research.example/tls"
TLS_EXCERPT = "TLS protects data in transit when certificate validation is enabled."


@pytest.fixture(autouse=True)
def offline_environment(monkeypatch):
    for name in list(os.environ):
        if name.upper().startswith(
            ("LLM_", "AGENT_", "DEEPSEEK_", "OPENAI_", "BRAVE_", "RESEARCH_")
        ):
            monkeypatch.delenv(name)

    def blocked(*args, **kwargs):
        raise AssertionError("Offline tests must not open sockets")

    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


@pytest.fixture
def settings():
    return Settings(_env_file=None, deepseek_api_key="test-secret-never-log")


@pytest.fixture
def sources():
    return FixtureSources()


class ScriptedModel:
    route = "deepseek"
    model_id = "scripted-offline"

    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def generate(self, schema, *, system, user, budget, role):
        budget.model(role)
        context = json.loads(user)
        self.calls.append({"schema": schema.__name__, "role": role, "context": context})
        response = next(self.responses)
        if callable(response):
            response = response(context)
        return schema.model_validate(response)


@pytest.fixture
def scripted():
    def make(responses):
        model = ScriptedModel(responses)
        return RoleModels(dict.fromkeys(ROLES, model)), model

    return make


def task(task_id="read", *, deps=(), deliverable="answer"):
    return ResearchTask(
        task_id=task_id,
        objective="Explain TLS scope and limitations",
        depends_on=list(deps),
        output_description="Supported findings",
        completion_criteria="Cite fetched text and identify uncertainty",
        deliverables=[deliverable],
    )


def plan(*tasks):
    return ResearchPlan(tasks=list(tasks or [task()]), required_deliverables=["answer"])


def submit(context):
    current_id = context["task"]["task_id"]
    ids = [item["evidence_id"] for item in context["evidence"]]
    return {
        "kind": "submit",
        "result": TaskResult(
            task_id=current_id,
            status="completed",
            summary="TLS scope established from fetched evidence.",
            findings=[Finding(text=TLS_EXCERPT, evidence_ids=[ids[-1]])],
        ).model_dump(),
    }


def extract(context):
    return {
        "kind": "extract",
        "source_id": context["sources"][-1]["source_id"],
        "excerpt": TLS_EXCERPT,
    }


def writer(context):
    findings = [
        finding for result in context["accepted_outputs"].values() for finding in result["findings"]
    ]
    return {
        "status": context["status"],
        "title": "TLS research",
        "summary": "Frozen-corpus synthesis.",
        "findings": findings,
        "gaps": [] if context["status"] == "complete" else ["Required work is unfinished"],
    }


def research_responses(research_plan=None):
    return [
        {"plan": (research_plan or plan()).model_dump()},
        {"kind": "search", "query": "TLS credentials"},
        {"kind": "fetch", "url": TLS_URL},
        extract,
        submit,
        {"decision": "accept", "reason": "Findings meet the criteria"},
        writer,
    ]
