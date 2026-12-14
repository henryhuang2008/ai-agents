import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import httpx
import pytest
from openai import OpenAI

from cot_research.config import ConfigurationError, Settings
from cot_research.llm.budget import BudgetExceeded, BudgetLedger
from cot_research.llm.gateway import GatewayError, LLMGateway
from cot_research.storage import read_json


def ledger(tmp_path):
    return BudgetLedger(
        tmp_path / "budget.json", Decimal(1), Decimal("0.30"), Decimal("1.20")
    )


def response():
    return {
        "id": "mock",
        "object": "chat.completion",
        "created": 1,
        "model": "deepseek-flash",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": '{"result":5}',
                    "reasoning_content": "must not be logged",
                },
            }
        ],
        "usage": {"prompt_tokens": 40, "completion_tokens": 8, "total_tokens": 48},
    }


def settings(paid=True):
    return Settings(
        "deepseek",
        "deepseek-flash",
        "https://api.deepseek.com",
        "test-secret-key",
        paid,
        Decimal(1),
    )


def test_parallel_reservations_cannot_exceed_cap(tmp_path):
    book = ledger(tmp_path)

    def reserve(_):
        try:
            return book.reserve(1_000_000, 0, "test")
        except BudgetExceeded:
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(x is not None for x in pool.map(reserve, range(8))) == 3
    assert book.total() == Decimal("0.90")
    # Pending reservations remain charged when the process resumes.
    assert ledger(tmp_path).total() == Decimal("0.90")


def test_usage_releases_only_unused_reservation(tmp_path):
    book = ledger(tmp_path)
    token = book.reserve(1000, 600, "test")
    assert book.total() == Decimal("0.00102")
    book.settle(token, 100, 50)
    assert book.total() == Decimal("0.00009")


def test_missing_usage_retains_reservation(tmp_path):
    book = ledger(tmp_path)
    token = book.reserve(1000, 600, "test")
    before = book.total()
    book.settle(token, None, None)
    assert book.total() == before


def test_gateway_sets_thinking_and_normalizes_usage(tmp_path, config):
    def handler(request):
        body = json.loads(request.content)
        assert body["thinking"] == {"type": "disabled"}
        assert body["max_tokens"] == config["max_output_tokens"]
        return httpx.Response(200, json=response())

    client = OpenAI(
        api_key="test-secret-key",
        base_url="https://api.deepseek.com",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    output = LLMGateway(settings(), config, ledger(tmp_path), client).complete(
        [{"role": "user", "content": "JSON sum"}], None, "test"
    )
    assert output["prompt_tokens"] == 40
    assert "reasoning_content" not in json.dumps(output)
    assert "test-secret-key" not in json.dumps(output)


def test_disabled_calls_never_reach_transport(tmp_path, config):
    class NeverCalled:
        @property
        def chat(self):
            pytest.fail("Disabled gateway reached the transport")

    llm = LLMGateway(settings(False), config, ledger(tmp_path), NeverCalled())
    with pytest.raises(BudgetExceeded):
        llm.complete([], None, "test")
    assert llm.ledger.total() == 0


def test_wrong_pricing_is_rejected(tmp_path, config):
    config["pricing_model"] = "different"
    with pytest.raises(ConfigurationError):
        LLMGateway(settings(), config, ledger(tmp_path), object())


def test_http_failure_is_sanitized_and_reservation_retained(tmp_path, config):
    client = OpenAI(
        api_key="test-secret-key",
        base_url="https://api.deepseek.com",
        max_retries=0,
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(
                    401, json={"error": {"message": "test-secret-key"}}
                )
            )
        ),
    )
    book = ledger(tmp_path)
    with pytest.raises(GatewayError) as exc:
        LLMGateway(settings(), config, book, client).complete([], None, "test")
    assert "test-secret-key" not in str(exc.value)
    assert book.total() > 0
    assert read_json(book.path)["requests"][0]["status"] == "reserved"


def test_openai_adapter_does_not_send_deepseek_thinking_parameter(tmp_path, config):
    config.update(
        provider="openai",
        model="compatible-model",
        pricing_provider="openai",
        pricing_model="compatible-model",
    )

    def handler(request):
        assert "thinking" not in json.loads(request.content)
        body = response()
        body["model"] = "compatible-model"
        return httpx.Response(200, json=body)

    client = OpenAI(
        api_key="openai-test-key",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    selected = Settings(
        "openai",
        "compatible-model",
        "https://api.openai.com/v1",
        "openai-test-key",
        True,
        Decimal(1),
    )
    assert (
        LLMGateway(selected, config, ledger(tmp_path), client).complete(
            [], None, "test"
        )["provider_model"]
        == "compatible-model"
    )


def test_retry_has_separate_reservation(tmp_path, config, monkeypatch):
    attempts = []
    monkeypatch.setattr("cot_research.llm.gateway.time.sleep", lambda seconds: None)

    def handler(request):
        attempts.append(1)
        return (
            httpx.Response(503, json={"error": {"message": "temporary"}})
            if len(attempts) == 1
            else httpx.Response(200, json=response())
        )

    client = OpenAI(
        api_key="test-secret-key",
        base_url="https://api.deepseek.com",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    book = ledger(tmp_path)
    LLMGateway(settings(), config, book, client).complete([], None, "test")
    requests = read_json(book.path)["requests"]
    assert len(requests) == 2
    assert requests[0]["status"] == "reserved"
    assert requests[1]["status"] == "usage_received"


@pytest.mark.parametrize("nested", [False, True])
def test_http_failure_exposes_safe_identifiers_without_raw_response(
    tmp_path, config, nested
):
    detail = {
        "type": "invalid_request_error",
        "code": "test-secret-key",
        "param": "response_format",
        "message": "private-provider-message test-secret-key",
        "failed_generation": "private-reasoning",
    }
    body = {"error": detail} if nested else detail
    client = OpenAI(
        api_key="test-secret-key",
        base_url="https://api.deepseek.com",
        max_retries=0,
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(400, json=body)
            )
        ),
    )
    book = ledger(tmp_path)
    try:
        with pytest.raises(GatewayError) as exc:
            LLMGateway(settings(), config, book, client).complete([], None, "test")
        message = str(exc.value)
        assert "HTTP 400" in message
        assert "type=invalid_request_error" in message
        assert "param=response_format" in message
        assert "test-secret-key" not in message
        assert "private-provider-message" not in message
        assert "private-reasoning" not in message
        assert book.total() > 0
    finally:
        client.close()


def test_reasoning_mode_must_match_experiment(tmp_path, config):
    config["thinking"] = "low"
    with pytest.raises(ConfigurationError, match="reasoning mode"):
        LLMGateway(settings(), config, ledger(tmp_path), object())


def test_provider_switch_keeps_previous_spending(tmp_path):
    path = tmp_path / "shared-budget.json"
    original = BudgetLedger(path, Decimal(1), Decimal("0.30"), Decimal("1.20"))
    token = original.reserve(1000, 1000, "deepseek")
    original.settle(token, 100, 100)
    spent = original.total()
    openai = BudgetLedger(path, Decimal(1), Decimal("0.20"), Decimal("0.50"))
    assert openai.total() == spent
    openai.reserve(1000, 1000, "openai")
    assert openai.total() == spent + Decimal("0.00070")


def test_provider_retry_after_is_respected_without_unbounded_wait(
    tmp_path, config, monkeypatch
):
    delays = []
    attempts = []
    monkeypatch.setattr("cot_research.llm.gateway.time.sleep", delays.append)

    def handler(request):
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(
                429,
                headers={"retry-after": "12"},
                json={"error": {"message": "rate limited"}},
            )
        return httpx.Response(200, json=response())

    client = OpenAI(
        api_key="test-secret-key",
        base_url="https://api.deepseek.com",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    LLMGateway(settings(), config, ledger(tmp_path), client).complete([], None, "test")
    assert delays == [12]
