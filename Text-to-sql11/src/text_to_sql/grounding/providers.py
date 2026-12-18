"""Explicit DeepSeek and Bailian clients for Stage 3."""

import asyncio
import math
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from llama_index.core.base.embeddings.base import BaseEmbedding
from llama_index.core.bridge.pydantic import PrivateAttr
from llama_index.llms.openai_like import OpenAILike
from openai import OpenAI, OpenAIError


class ProviderError(RuntimeError):
    """Provider failure without request contents or credentials."""


def env(name, default=""):
    return os.environ.get(name, default).strip()


def required(name):
    value = env(name)
    if not value:
        raise ValueError(f"Set {name} in .env before using this provider.")
    return value


def integer_setting(name, default, minimum, maximum):
    try:
        value = int(env(name, str(default)))
    except ValueError as error:
        raise ValueError(f"{name} must be an integer.") from error
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.")
    return value


def https_endpoint(name, value):
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https" or not parsed.hostname or parsed.username
        or parsed.password or parsed.query or parsed.fragment
        or parsed.port not in (None, 443)
    ):
        raise ValueError(f"{name} must be an HTTPS API base URL without credentials or query parameters.")
    return parsed


@dataclass(frozen=True)
class DeepSeekSettings:
    api_key: str = field(repr=False)
    base_url: str
    model: str
    timeout: int
    retries: int
    max_output_tokens: int

    @classmethod
    def from_env(cls):
        base_url = env("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
        endpoint = https_endpoint("DEEPSEEK_BASE_URL", base_url)
        if endpoint.hostname != "api.deepseek.com" or endpoint.path not in ("", "/v1"):
            raise ValueError("DEEPSEEK_BASE_URL must use the official DeepSeek API endpoint.")
        return cls(
            required("DEEPSEEK_API_KEY"), base_url, env("DEEPSEEK_MODEL", "deepseek-flash"),
            integer_setting("DEEPSEEK_TIMEOUT_SECONDS", 12, 1, 30),
            integer_setting("DEEPSEEK_MAX_RETRIES", 0, 0, 1),
            integer_setting("DEEPSEEK_MAX_OUTPUT_TOKENS", 1024, 32, 4096),
        )


@dataclass(frozen=True)
class BailianSettings:
    api_key: str = field(repr=False)
    base_url: str
    region: str
    workspace: str
    model: str
    dimensions: int
    timeout: int
    retries: int
    batch_size: int
    max_input_bytes: int

    @classmethod
    def from_env(cls):
        base_url = required("BAILIAN_BASE_URL").rstrip("/")
        endpoint = https_endpoint("BAILIAN_BASE_URL", base_url)
        host = endpoint.hostname
        parts = host.split(".")
        regional = {
            "dashscope.aliyuncs.com": "cn-beijing",
            "dashscope-intl.aliyuncs.com": "ap-southeast-1",
        }
        workspace = ""
        if host in regional:
            region = regional[host]
        elif len(parts) == 5 and parts[2:] == ["maas", "aliyuncs", "com"]:
            workspace, region = parts[:2]
        else:
            raise ValueError("BAILIAN_BASE_URL must use the Bailian embedding API host from the workspace.")
        if endpoint.path != "/compatible-mode/v1":
            raise ValueError("BAILIAN_BASE_URL must end in /compatible-mode/v1, without /embeddings.")
        if env("BAILIAN_REGION", region) not in ("", region):
            raise ValueError("BAILIAN_REGION does not match the API base URL.")
        configured_workspace = env("BAILIAN_WORKSPACE_ID")
        if workspace and configured_workspace and workspace != configured_workspace:
            raise ValueError("BAILIAN_WORKSPACE_ID does not match the API base URL.")
        model = env("BAILIAN_EMBEDDING_MODEL", "text-embedding-v4")
        dimensions = integer_setting("BAILIAN_EMBEDDING_DIMENSIONS", 1024, 1, 8192)
        if model == "text-embedding-v4" and dimensions not in (64, 128, 256, 512, 768, 1024, 1536, 2048):
            raise ValueError("BAILIAN_EMBEDDING_DIMENSIONS is unsupported by text-embedding-v4.")
        return cls(
            required("DASHSCOPE_API_KEY"), base_url, region, workspace or configured_workspace,
            model, dimensions,
            integer_setting("BAILIAN_TIMEOUT_SECONDS", 8, 1, 30),
            integer_setting("BAILIAN_MAX_RETRIES", 0, 0, 1),
            integer_setting("BAILIAN_BATCH_SIZE", 10, 1, 10),
            integer_setting("BAILIAN_MAX_INPUT_BYTES", 4096, 256, 8192),
        )

    def index_metadata(self):
        return {
            "provider": "bailian", "endpoint": self.base_url, "region": self.region,
            "workspace": self.workspace, "model": self.model, "dimensions": self.dimensions,
            "input_byte_limit": self.max_input_bytes,
        }


def provider_error(name, error):
    status = getattr(error, "status_code", None)
    label = f"HTTP {status}" if status else type(error).__name__
    return ProviderError(f"{name} request failed ({label}).")


def deepseek_model(settings):
    return OpenAILike(
        model=settings.model,
        api_key=settings.api_key,
        api_base=settings.base_url,
        is_chat_model=True,
        is_function_calling_model=False,
        context_window=32768,
        max_tokens=settings.max_output_tokens,
        timeout=settings.timeout,
        max_retries=settings.retries,
        additional_kwargs={"extra_body": {"thinking": {"type": "disabled"}}},
    )


def check_deepseek(settings):
    from llama_index.core.llms import ChatMessage

    try:
        reply = deepseek_model(settings).chat([
            ChatMessage(role="user", content="Reply with the single word READY."),
        ])
    except OpenAIError as error:
        raise provider_error("DeepSeek", error) from None
    if not (reply.message.content or "").strip():
        raise ProviderError("DeepSeek returned no chat content.")
    return {"provider": "deepseek", "model": settings.model, "endpoint": settings.base_url, "verified": True}


def valid_vector(value, dimensions):
    return (
        isinstance(value, list) and len(value) == dimensions
        and all(type(item) in (int, float) and math.isfinite(item) for item in value)
        and any(value)
    )


class BailianEmbedding(BaseEmbedding):
    """Delegate LlamaIndex text and query embeddings to the configured Bailian workspace."""

    _client: OpenAI = PrivateAttr()
    _config: BailianSettings = PrivateAttr()
    _usage_tokens: int = PrivateAttr(default=0)
    _usage_responses: int = PrivateAttr(default=0)

    def __init__(self, config, client=None):
        super().__init__(model_name=config.model, embed_batch_size=config.batch_size)
        self._config = config
        self._client = client if client is not None else OpenAI(
            api_key=config.api_key, base_url=config.base_url,
            timeout=config.timeout, max_retries=config.retries,
        )

    @property
    def token_usage(self):
        return self._usage_tokens, self._usage_responses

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
            raise provider_error("Bailian", error) from None
        except (TypeError, ValueError, AttributeError):
            raise ProviderError("Bailian returned an invalid embedding response.") from None

        tokens = getattr(getattr(response, "usage", None), "total_tokens", None)
        if type(tokens) is int and tokens >= 0:
            self._usage_tokens += tokens
            self._usage_responses += 1

        ordered = {}
        for item in getattr(response, "data", None) or []:
            position = getattr(item, "index", None)
            vector = getattr(item, "embedding", None)
            if type(position) is not int or not 0 <= position < len(texts) or position in ordered:
                raise ProviderError("Bailian returned an invalid or duplicate batch position.")
            if not valid_vector(vector, self._config.dimensions):
                raise ProviderError("Bailian returned an invalid vector or unexpected dimensions.")
            ordered[position] = vector
        if len(ordered) != len(texts):
            raise ProviderError("Bailian returned an incomplete embedding batch.")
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
