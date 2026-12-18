"""Explicit Bailian embedding configuration and LlamaIndex adapter."""

import asyncio
from dataclasses import dataclass, field
import math
import os
from urllib.parse import urlsplit

from llama_index.core.base.embeddings.base import BaseEmbedding
from llama_index.core.bridge.pydantic import PrivateAttr
from openai import OpenAI, OpenAIError

from settings import OfflineSettings


class ProviderError(RuntimeError):
    """Bailian failed without exposing credentials or request contents."""


def _integer_setting(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        raise ValueError(f"{name} must be an integer.") from None
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.")
    return value


@dataclass(frozen=True)
class BailianConfig:
    api_key: str = field(repr=False)
    base_url: str
    region: str
    workspace: str
    model: str
    dimensions: int
    timeout: int = 15
    retries: int = 0
    batch_size: int = 10
    max_input_bytes: int = 4096

    @classmethod
    def from_settings(cls, settings: OfflineSettings) -> "BailianConfig":
        if not settings.bailian_api_key.strip():
            raise ValueError("Set DASHSCOPE_API_KEY before generating embeddings.")
        base_url = settings.bailian_base_url.strip().rstrip("/")
        endpoint = urlsplit(base_url)
        if (endpoint.scheme != "https" or not endpoint.hostname or endpoint.username or endpoint.password
                or endpoint.query or endpoint.fragment or endpoint.port not in (None, 443)):
            raise ValueError("BAILIAN_BASE_URL must be an HTTPS API base URL without credentials or query parameters.")
        if endpoint.path != "/compatible-mode/v1":
            raise ValueError("BAILIAN_BASE_URL must end in /compatible-mode/v1.")

        regional = {"dashscope.aliyuncs.com": "cn-beijing", "dashscope-intl.aliyuncs.com": "ap-southeast-1"}
        host_parts = endpoint.hostname.split(".")
        workspace = ""
        if endpoint.hostname in regional:
            region = regional[endpoint.hostname]
        elif len(host_parts) == 5 and host_parts[2:] == ["maas", "aliyuncs", "com"]:
            workspace, region = host_parts[:2]
        else:
            raise ValueError("BAILIAN_BASE_URL must use an official Bailian regional or workspace API host.")
        if settings.bailian_region and settings.bailian_region != region:
            raise ValueError("BAILIAN_REGION does not match the API endpoint.")
        if workspace and settings.bailian_workspace_id and settings.bailian_workspace_id != workspace:
            raise ValueError("BAILIAN_WORKSPACE_ID does not match the API endpoint.")

        model = settings.embedding_model.strip()
        dimensions = settings.embedding_dimensions
        if not model or not 1 <= dimensions <= 8192:
            raise ValueError("Set a valid Bailian model and embedding dimension.")
        if model == "text-embedding-v4" and dimensions not in (64, 128, 256, 512, 768, 1024, 1536, 2048):
            raise ValueError("BAILIAN_EMBEDDING_DIMENSIONS is unsupported by text-embedding-v4.")

        return cls(
            settings.bailian_api_key.strip(), base_url, region, workspace or settings.bailian_workspace_id,
            model, dimensions, _integer_setting("BAILIAN_TIMEOUT_SECONDS", 15, 1, 60),
            _integer_setting("BAILIAN_MAX_RETRIES", 0, 0, 1),
            _integer_setting("BAILIAN_BATCH_SIZE", 10, 1, 10),
            _integer_setting("BAILIAN_MAX_INPUT_BYTES", 4096, 256, 8192),
        )

    def index_metadata(self) -> dict:
        return {
            "provider": "bailian", "endpoint": self.base_url, "region": self.region,
            "workspace": self.workspace, "model": self.model, "dimensions": self.dimensions,
            "input_byte_limit": self.max_input_bytes, "encoding_format": "float",
        }


def valid_vector(value, dimensions: int) -> bool:
    if not isinstance(value, list) or len(value) != dimensions:
        return False
    try:
        return all(type(item) in (int, float) and math.isfinite(item) for item in value) and any(value)
    except OverflowError:
        return False


class BailianEmbedding(BaseEmbedding):
    """Route LlamaIndex embeddings through the configured Bailian endpoint."""

    _client: OpenAI = PrivateAttr()
    _config: BailianConfig = PrivateAttr()
    _owns_client: bool = PrivateAttr()
    _usage_tokens: int = PrivateAttr(default=0)

    def __init__(self, config: BailianConfig, client=None):
        super().__init__(model_name=config.model, embed_batch_size=config.batch_size)
        self._config = config
        self._owns_client = client is None
        self._client = client if client is not None else OpenAI(
            api_key=config.api_key, base_url=config.base_url,
            timeout=config.timeout, max_retries=config.retries,
        )

    @property
    def token_usage(self) -> int:
        return self._usage_tokens

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _get_text_embeddings(self, texts):
        if not 1 <= len(texts) <= self._config.batch_size:
            raise ValueError("Bailian embedding batch size exceeds the configured limit.")
        if any(not text.strip() or len(text.encode("utf-8")) > self._config.max_input_bytes for text in texts):
            raise ValueError("Embedding input is empty or exceeds the configured UTF-8 byte limit.")
        try:
            response = self._client.embeddings.create(
                model=self._config.model, input=texts, dimensions=self._config.dimensions,
                encoding_format="float",
            )
        except OpenAIError as error:
            status = getattr(error, "status_code", None)
            label = f"HTTP {status}" if status else type(error).__name__
            raise ProviderError(f"Bailian embedding request failed ({label}).") from None
        except (TypeError, ValueError, AttributeError):
            raise ProviderError("Bailian returned an invalid embedding response.") from None

        response_model = getattr(response, "model", None)
        if response_model and response_model != self._config.model:
            raise ProviderError("Bailian returned an unexpected embedding model.")
        data = getattr(response, "data", None)
        if not isinstance(data, (list, tuple)):
            raise ProviderError("Bailian returned an invalid embedding batch.")
        ordered = {}
        for item in data:
            position = getattr(item, "index", None)
            vector = getattr(item, "embedding", None)
            if type(position) is not int or not 0 <= position < len(texts) or position in ordered:
                raise ProviderError("Bailian returned an invalid or duplicate batch position.")
            if not valid_vector(vector, self._config.dimensions):
                raise ProviderError("Bailian returned an invalid vector or unexpected dimensions.")
            ordered[position] = vector
        if len(ordered) != len(texts):
            raise ProviderError("Bailian returned an incomplete embedding batch.")

        tokens = getattr(getattr(response, "usage", None), "total_tokens", None)
        if type(tokens) is int and tokens >= 0:
            self._usage_tokens += tokens
        return [ordered[index] for index in range(len(texts))]

    def _get_text_embedding(self, text):
        return self._get_text_embeddings([text])[0]

    def _get_query_embedding(self, query):
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query):
        return await asyncio.to_thread(self._get_query_embedding, query)

    async def _aget_text_embedding(self, text):
        return await asyncio.to_thread(self._get_text_embedding, text)

    async def _aget_text_embeddings(self, texts):
        return await asyncio.to_thread(self._get_text_embeddings, texts)


def smoke_test(embedding: BailianEmbedding) -> None:
    vectors = embedding.get_text_embedding_batch(["Embedding connection check.", "Second synthetic check."])
    if len(vectors) != 2:
        raise ProviderError("Bailian smoke test returned an incomplete batch.")
