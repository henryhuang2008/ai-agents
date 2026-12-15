"""Explicit Bailian native API adapter with dimensions and input roles."""

import asyncio
import math
from threading import BoundedSemaphore
from typing import Any

import httpx
from llama_index.core.base.embeddings.base import BaseEmbedding
from pydantic import PrivateAttr

from graph_rag.config import ConfigurationError, Settings
from graph_rag.llm.transport import ProviderResponseError, request_with_retries


def estimated_embedding_tokens(text: str) -> int:
    """Conservative UTF-8 byte estimate, not the provider's exact token count."""
    return len(text.encode("utf-8"))


def validate_vectors(payload: Any, count: int, dimensions: int) -> list[list[float]]:
    try:
        entries = payload["output"]["embeddings"]
        if not isinstance(entries, list) or len(entries) != count:
            raise ValueError
        vectors: list[list[float] | None] = [None] * count
        for entry in entries:
            index = entry["text_index"]
            vector = entry["embedding"]
            if (
                type(index) is not int
                or not 0 <= index < count
                or vectors[index] is not None
                or not isinstance(vector, list)
                or len(vector) != dimensions
            ):
                raise ValueError
            if any(type(value) not in (int, float) or not math.isfinite(value) for value in vector):
                raise ValueError
            if not any(vector):
                raise ValueError
            vectors[index] = [float(value) for value in vector]
        if any(vector is None for vector in vectors):
            raise ValueError
        return [vector for vector in vectors if vector is not None]
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ProviderResponseError(
            "Bailian returned missing, duplicate, non-finite, zero, or incorrectly sized vectors"
        ) from None


class BailianEmbedding(BaseEmbedding):
    """LlamaIndex embeddings using DashScope's native text-embedding endpoint.

    Keep provider state private so LlamaIndex model serialization never includes keys.
    The adapter preserves returned vectors and uses cosine similarity downstream.
    """

    _client: httpx.Client = PrivateAttr()
    _settings: Settings = PrivateAttr()
    _limit: BoundedSemaphore = PrivateAttr()
    _usage: dict[str, int] = PrivateAttr(
        default_factory=lambda: dict(requests=0, retries=0, request_ms=0)
    )

    def __init__(self, settings: Settings, *, transport: httpx.BaseTransport | None = None):
        if settings.dashscope_api_key is None:
            raise ConfigurationError("Missing required settings: DASHSCOPE_API_KEY")
        if not str(settings.embedding_base_url).rstrip("/").endswith("/api/v1"):
            raise ConfigurationError("EMBEDDING_BASE_URL must be a native DashScope /api/v1 URL")
        if settings.embedding_batch_size > 10:
            raise ConfigurationError("The validated text-embedding-v4 batch limit is 10 texts")
        super().__init__(
            model_name=settings.embedding_model,
            embed_batch_size=settings.embedding_batch_size,
        )
        self._settings = settings
        self._limit = BoundedSemaphore(settings.embedding_concurrency)
        self._client = httpx.Client(
            base_url=str(settings.embedding_base_url).rstrip("/") + "/",
            headers={"Authorization": "Bearer " + settings.dashscope_api_key.get_secret_value()},
            timeout=settings.embedding_timeout_seconds,
            transport=transport,
            follow_redirects=False,
        )

    @property
    def usage(self) -> dict[str, int]:
        return dict(self._usage)

    def _batch(self, texts: list[str], role: str) -> list[list[float]]:
        def operation() -> httpx.Response:
            response = self._client.post(
                "services/embeddings/text-embedding/text-embedding",
                json={
                    "model": self.model_name,
                    "input": {"texts": texts},
                    "parameters": {
                        "text_type": role,
                        "dimension": self._settings.embedding_dimensions,
                    },
                },
            )
            response.raise_for_status()
            return response

        with self._limit:
            response = request_with_retries(
                "Bailian", operation, self._settings.embedding_max_retries, metrics=self._usage
            )
        try:
            payload = response.json()
        except ValueError:
            raise ProviderResponseError("Bailian returned invalid JSON") from None
        vectors = validate_vectors(payload, len(texts), self._settings.embedding_dimensions)
        for key, value in payload.get("usage", {}).items():
            if type(value) is int and value >= 0:
                self._usage[key] = self._usage.get(key, 0) + value
        return vectors

    def _embed(self, texts: list[str], role: str) -> list[list[float]]:
        result: list[list[float]] = []
        batch: list[str] = []
        budget = 0
        for text in texts:
            size = estimated_embedding_tokens(text)
            if not text.strip() or size > self._settings.embedding_max_request_bytes:
                raise ConfigurationError(
                    "Embedding input is blank or exceeds the conservative request budget; split it"
                )
            if batch and (
                len(batch) == self.embed_batch_size
                or budget + size > self._settings.embedding_max_request_bytes
            ):
                result.extend(self._batch(batch, role))
                batch, budget = [], 0
            batch.append(text)
            budget += size
        if batch:
            result.extend(self._batch(batch, role))
        return result

    def _get_text_embedding(self, text: str) -> list[float]:
        return self._embed([text], "document")[0]

    def _get_text_embeddings(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "document")

    def _get_query_embedding(self, query: str) -> list[float]:
        return self._embed([query], "query")[0]

    async def _aget_query_embedding(self, query: str) -> list[float]:
        return await asyncio.to_thread(self._get_query_embedding, query)

    async def _aget_text_embedding(self, text: str) -> list[float]:
        return await asyncio.to_thread(self._get_text_embedding, text)

    def close(self) -> None:
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        self.close()
