import json

import httpx
import pytest
from openai import OpenAI

from plan_and_execute.agent.runtime.budget import BudgetExceeded, RunBudget
from plan_and_execute.config import Settings
from plan_and_execute.llm.gateway import Gateway, GatewayError
from plan_and_execute.models import ReviewDecision


def completion(content):
    return {
        "id": "test",
        "object": "chat.completion",
        "created": 0,
        "model": "test",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }


def client(handler):
    return OpenAI(
        api_key="test-secret",
        base_url="https://api.deepseek.com/v1",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def generate(gateway, budget):
    return gateway.generate(
        ReviewDecision, system="Review", user="{}", budget=budget, role="reviewer"
    )


def test_sdk_payload_and_usage(settings):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, json=completion('{"decision":"accept","reason":"supported"}'))

    gateway = Gateway(settings, "reviewer", client(handle))
    budget = RunBudget(settings)
    assert generate(gateway, budget).decision == "accept"
    payload = json.loads(requests[0].content)
    assert payload["model"] == "deepseek-chat"
    assert payload["response_format"] == {"type": "json_object"}
    assert budget.model_calls == 1
    assert gateway.usage[0]["tokens"]["total"] == 15


def test_one_repair_counts_as_an_attempt(settings):
    contents = iter(["not json", '{"decision":"accept","reason":"corrected"}'])
    gateway = Gateway(
        settings,
        "reviewer",
        client(lambda request: httpx.Response(200, json=completion(next(contents)))),
    )
    budget = RunBudget(settings)
    assert generate(gateway, budget).decision == "accept"
    assert budget.model_calls == 2 and gateway.usage[1]["repair"]


def test_invalid_second_output_stops(settings):
    gateway = Gateway(
        settings, "reviewer", client(lambda request: httpx.Response(200, json=completion("{}")))
    )
    budget = RunBudget(settings)
    with pytest.raises(GatewayError, match="one repair"):
        generate(gateway, budget)
    assert budget.model_calls == 2


@pytest.mark.parametrize("status,attempts", [(401, 1), (400, 1), (404, 1), (429, 3), (503, 3)])
def test_errors_and_retries_are_bounded_and_sanitized(settings, status, attempts):
    gateway = Gateway(
        settings,
        "reviewer",
        client(
            lambda request: httpx.Response(
                status, json={"error": {"message": "test-secret-raw-error"}}
            )
        ),
        sleep=lambda delay: None,
    )
    budget = RunBudget(settings)
    with pytest.raises(GatewayError) as error:
        generate(gateway, budget)
    assert "test-secret" not in str(error.value)
    assert budget.model_calls == attempts


def test_retry_cannot_exceed_global_model_budget(settings):
    settings = Settings(_env_file=None, **{**settings.model_dump(), "agent_max_model_calls": 2})
    gateway = Gateway(
        settings,
        "reviewer",
        client(lambda request: httpx.Response(429, json={"error": {"message": "rate limit"}})),
        sleep=lambda delay: None,
    )
    budget = RunBudget(settings)
    with pytest.raises(BudgetExceeded, match="model_call_limit"):
        generate(gateway, budget)
    assert budget.model_calls == 1


def test_deadline_after_response_rejects_late_output(settings):
    now = [0.0]

    def handle(request):
        now[0] = 400
        return httpx.Response(200, json=completion('{"decision":"accept","reason":"late"}'))

    gateway = Gateway(settings, "reviewer", client(handle))
    with pytest.raises(BudgetExceeded, match="runtime"):
        generate(gateway, RunBudget(settings, clock=lambda: now[0]))


@pytest.mark.parametrize(
    "route,url",
    [("deepseek", "https://api.deepseek.com/v1/"), ("openai", "https://api.openai.com/v1/")],
)
def test_provider_factory_disables_sdk_retries(route, url):
    settings = Settings(
        _env_file=None,
        llm_default_route=route,
        **{f"{route}_api_key": "secret", f"llm_{route}_model": "chosen"},
    )
    gateway = Gateway(settings, "planner")
    assert str(gateway.client.base_url) == url
    assert gateway.client.max_retries == 0
    assert gateway.model_id == "chosen"
    gateway.client.close()
