"""Provider contracts use synthetic HTTP responses and never call paid APIs."""

import asyncio
import json
import math

import httpx
import pytest
from pydantic import BaseModel, ConfigDict

from graph_rag.config import ConfigurationError, Settings
from graph_rag.llm.deepseek import DeepSeekClient
from graph_rag.llm.embeddings import (
    BailianEmbedding,
    estimated_embedding_tokens,
    validate_vectors,
)
from graph_rag.llm.transport import ProviderError, ProviderResponseError, request_with_retries


def settings(**kwargs):
    return Settings(
        _env_file=None,
        dashscope_api_key="private-bailian-key",
        deepseek_api_key="private-deepseek-key",
        deepseek_model="deepseek-flash",
        embedding_dimensions=3,
        **kwargs,
    )


def embedding_reply(vectors, indices=None):
    return {
        "output": {
            "embeddings": [
                {"text_index": index, "embedding": vector}
                for index, vector in zip(
                    indices if indices is not None else range(len(vectors)), vectors, strict=True
                )
            ]
        },
        "usage": {"total_tokens": 4},
    }


def chat_reply(content, finish_reason="stop"):
    return {
        "id": "synthetic",
        "object": "chat.completion",
        "created": 0,
        "model": "deepseek-flash",
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
    }


def test_bailian_forwards_native_endpoint_dimensions_roles_and_own_key():
    requests = []

    def handle(request):
        requests.append(request)
        assert request.headers["Authorization"] == "Bearer private-bailian-key"
        body = json.loads(request.content)
        assert body["parameters"]["dimension"] == 3
        assert body["model"] == "text-embedding-v4"
        assert body["input"]["texts"] == ["raw text without model prefixes"]
        return httpx.Response(200, json=embedding_reply([[1, 0, 0]]))

    config = settings(embedding_base_url="https://regional.example/api/v1")
    with BailianEmbedding(config, transport=httpx.MockTransport(handle)) as adapter:
        adapter.get_text_embedding("raw text without model prefixes")
        adapter.get_query_embedding("raw text without model prefixes")
        assert "private-bailian-key" not in adapter.model_dump_json()
        assert adapter.usage["total_tokens"] == 8
    assert str(requests[0].url) == (
        "https://regional.example/api/v1/services/embeddings/text-embedding/text-embedding"
    )
    assert [json.loads(request.content)["parameters"]["text_type"] for request in requests] == [
        "document",
        "query",
    ]


def test_batch_output_is_reordered_by_input_index():
    def handle(request):
        assert json.loads(request.content)["input"]["texts"] == ["first", "second"]
        return httpx.Response(200, json=embedding_reply([[0, 1, 0], [1, 0, 0]], [1, 0]))

    with BailianEmbedding(
        settings(embedding_batch_size=2), transport=httpx.MockTransport(handle)
    ) as adapter:
        result = adapter.get_text_embedding_batch(["first", "second"])
    assert result == [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]


@pytest.mark.parametrize(
    "payload",
    [
        embedding_reply([[1, 0]]),
        embedding_reply([[0, 0, 0]]),
        embedding_reply([[math.inf, 0, 0]]),
        embedding_reply([[True, 0, 0]]),
        embedding_reply([[1, 0, 0]], [True]),
        embedding_reply([[1, 0, 0]], [3]),
        {"output": {"embeddings": []}},
        {"error": "private response content"},
    ],
)
def test_invalid_embeddings_fail_without_response_content(payload):
    with pytest.raises(ProviderResponseError) as error:
        validate_vectors(payload, 1, 3)
    assert "private response content" not in str(error.value)


def test_duplicate_batch_indices_are_rejected():
    with pytest.raises(ProviderResponseError):
        validate_vectors(embedding_reply([[1, 0, 0], [0, 1, 0]], [0, 0]), 2, 3)


def test_conservative_request_budget_splits_batches_before_request():
    sizes = []

    def handle(request):
        texts = json.loads(request.content)["input"]["texts"]
        sizes.append(len(texts))
        return httpx.Response(200, json=embedding_reply([[1, 0, 0]] * len(texts)))

    with BailianEmbedding(
        settings(embedding_batch_size=2, embedding_max_request_bytes=5),
        transport=httpx.MockTransport(handle),
    ) as adapter:
        adapter.get_text_embedding_batch(["abc", "def"])
        with pytest.raises(ConfigurationError, match="split"):
            adapter.get_text_embedding("oversized")
    assert sizes == [1, 1]
    assert estimated_embedding_tokens("泵") == 3


def test_async_role_methods_work_without_network():
    with BailianEmbedding(
        settings(),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=embedding_reply([[1, 0, 0]]))
        ),
    ) as adapter:
        assert asyncio.run(adapter.aget_query_embedding("query")) == [1.0, 0.0, 0.0]


def test_compatible_mode_url_is_not_mistaken_for_native_transport():
    with pytest.raises(ConfigurationError, match="native"):
        BailianEmbedding(settings(embedding_base_url="https://example.com/compatible-mode/v1"))


def test_deepseek_adapter_forwards_model_json_control_and_separate_key():
    requests = []

    class Reply(BaseModel):
        model_config = ConfigDict(extra="forbid")
        status: str

    def handle(request):
        requests.append(request)
        assert request.headers["Authorization"] == "Bearer private-deepseek-key"
        body = json.loads(request.content)
        assert body["model"] == "deepseek-flash"
        assert body["thinking"] == {"type": "disabled"}
        assert body["response_format"] == {"type": "json_object"}
        return httpx.Response(200, json=chat_reply('{"status":"ok"}'))

    with DeepSeekClient(settings(), transport=httpx.MockTransport(handle)) as adapter:
        assert adapter.complete_json("Return status ok.", Reply).status == "ok"
        assert adapter.usage["total_tokens"] == 8
        assert "private-deepseek-key" not in repr(adapter)
    assert str(requests[0].url).endswith("/chat/completions")


@pytest.mark.parametrize("content", ['{"wrong":1}', "not json"])
def test_json_mode_still_requires_local_schema_validation(content):
    class Reply(BaseModel):
        model_config = ConfigDict(extra="forbid")
        status: str

    with DeepSeekClient(
        settings(),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=chat_reply(content))
        ),
    ) as adapter:
        with pytest.raises(ProviderResponseError, match="schema"):
            adapter.complete_json("Return status.", Reply)


def test_truncated_deepseek_response_is_rejected():
    with DeepSeekClient(
        settings(),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=chat_reply("partial", "length"))
        ),
    ) as adapter:
        with pytest.raises(ProviderResponseError, match="finish"):
            adapter.complete("Return a reply.")


def test_retry_honors_retry_after_without_real_sleep():
    attempts = []
    delays = []

    def handle(request):
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(429, headers={"retry-after": "2"})
        return httpx.Response(200, json={"ok": True})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:

        def operation():
            response = client.get("https://example.com")
            response.raise_for_status()
            return response

        result = request_with_retries("test", operation, 2, sleep=delays.append)
    assert result.status_code == 200
    assert len(attempts) == 2
    assert delays == [2.0]


def test_authentication_failures_do_not_retry_or_echo_provider_body():
    attempts = []
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(401, json={"error": "private-key"})
        )
    ) as client:

        def operation():
            attempts.append(1)
            response = client.get("https://example.com")
            response.raise_for_status()

        with pytest.raises(ProviderError) as error:
            request_with_retries("test", operation, 3, sleep=lambda _: None)
    assert len(attempts) == 1
    assert "private-key" not in str(error.value)
    assert "401" in str(error.value)
