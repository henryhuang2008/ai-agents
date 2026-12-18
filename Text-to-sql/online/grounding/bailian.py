"""Explicit Bailian query embedding configuration for the online project."""

import asyncio
from dataclasses import dataclass, field
import math
import os
from urllib.parse import urlsplit

from llama_index.core.base.embeddings.base import BaseEmbedding
from llama_index.core.bridge.pydantic import PrivateAttr
from openai import OpenAI, OpenAIError

from settings import OnlineSettings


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
    max_input_bytes: int = 4096

    @classmethod
    def from_settings(cls, settings: OnlineSettings) -> "BailianConfig":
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


class BailianQueryEmbedding(BaseEmbedding):
    """Embed online questions using the compatible Bailian endpoint."""

    _client: OpenAI = PrivateAttr()
    _config: BailianConfig = PrivateAttr()
    _owns_client: bool = PrivateAttr()
    _usage_tokens: int = PrivateAttr(default=0)

    def __init__(self, config: BailianConfig, client=None):
        super().__init__(model_name=config.model, embed_batch_size=1)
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

    def _get_query_embedding(self, query):
        if not query.strip() or len(query.encode("utf-8")) > self._config.max_input_bytes:
            raise ValueError("Question is empty or exceeds the configured UTF-8 byte limit.")
        try:
            response = self._client.embeddings.create(
                model=self._config.model, input=[query], dimensions=self._config.dimensions,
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
        if (not isinstance(data, (list, tuple)) or len(data) != 1
                or type(getattr(data[0], "index", None)) is not int or data[0].index != 0):
            raise ProviderError("Bailian returned an invalid query embedding batch.")
        vector = getattr(data[0], "embedding", None)
        if not valid_vector(vector, self._config.dimensions):
            raise ProviderError("Bailian returned an invalid vector or unexpected dimensions.")

        tokens = getattr(getattr(response, "usage", None), "total_tokens", None)
        if type(tokens) is int and tokens >= 0:
            self._usage_tokens += tokens
        return vector

    def _get_text_embedding(self, text):
        raise ProviderError("Catalog document embeddings must be prepared by the offline project.")

    async def _aget_query_embedding(self, query):
        return await asyncio.to_thread(self._get_query_embedding, query)

    async def _aget_text_embedding(self, text):
        return self._get_text_embedding(text)
