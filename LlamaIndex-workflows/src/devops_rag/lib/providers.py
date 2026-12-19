from __future__ import annotations

import asyncio
from _thread import LockType
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from threading import Lock
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from pydantic import SecretStr
from qdrant_client import AsyncQdrantClient

from devops_rag.config import Settings

if TYPE_CHECKING:
    from langchain_deepseek import ChatDeepSeek
    from llama_index.embeddings.langchain import LangchainEmbedding


class MissingProviderKeyError(ValueError):
    pass


class ProviderError(RuntimeError):
    pass


class ProviderOutputError(ProviderError):
    pass


class BailianRequestBudgetExceeded(ProviderError):
    pass


@dataclass(slots=True)
class BailianRequestBudget:
    limit: int
    _used: int = field(default=0, init=False)
    _lock: LockType = field(default_factory=Lock, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.limit < 0:
            raise ValueError("Bailian request budget cannot be negative.")

    @property
    def used(self) -> int:
        with self._lock:
            return self._used

    def claim(self) -> None:
        with self._lock:
            if self._used >= self.limit:
                raise BailianRequestBudgetExceeded(
                    f"Bailian request budget reached ({self.limit})."
                )
            self._used += 1


_default_bailian_budget: BailianRequestBudget | None = None


@contextmanager
def use_bailian_request_budget(budget: BailianRequestBudget) -> Iterator[None]:
    global _default_bailian_budget
    previous = _default_bailian_budget
    _default_bailian_budget = budget
    try:
        yield
    finally:
        _default_bailian_budget = previous


def _budgeted_call[T](
    call: Callable[..., T],
    budget: BailianRequestBudget | None,
    **kwargs: Any,
) -> T:
    if budget is not None:
        budget.claim()
    return call(**kwargs)


def budgeted_bailian_client(
    call: Callable[..., Any],
    budget: BailianRequestBudget | None,
    **kwargs: Any,
) -> SimpleNamespace:
    active_budget = _default_bailian_budget or budget
    return SimpleNamespace(call=partial(_budgeted_call, call, active_budget, **kwargs))


def provider_keys_configured(settings: Settings) -> bool:
    keys = (settings.deepseek_api_key, settings.dashscope_api_key)
    return all(key is not None and bool(key.get_secret_value().strip()) for key in keys)


def _require_api_key(key: SecretStr | None, variable: str) -> SecretStr:
    if key is None or not key.get_secret_value().strip():
        raise MissingProviderKeyError(f"Missing required provider key: {variable}")
    return key


def create_chat_model(settings: Settings) -> ChatDeepSeek:
    from langchain_deepseek import ChatDeepSeek

    return ChatDeepSeek(
        model=settings.deepseek_model,
        api_key=_require_api_key(settings.deepseek_api_key, "DEEPSEEK_API_KEY"),
        timeout=settings.provider_timeout_seconds,
        max_retries=1,
    )


async def close_chat_model(client: ChatDeepSeek) -> None:
    try:
        if client.root_async_client is not None:
            await client.root_async_client.close()
    finally:
        if client.root_client is not None:
            await asyncio.to_thread(client.root_client.close)


def create_embeddings(
    settings: Settings,
    budget: BailianRequestBudget | None = None,
) -> LangchainEmbedding:
    import dashscope
    from langchain_community.embeddings import DashScopeEmbeddings
    from llama_index.embeddings.langchain import LangchainEmbedding

    api_key = _require_api_key(settings.dashscope_api_key, "DASHSCOPE_API_KEY")
    dashscope.base_http_api_url = str(settings.bailian_endpoint).rstrip("/")
    embeddings = DashScopeEmbeddings(
        model=settings.bailian_embedding_model,
        dashscope_api_key=api_key.get_secret_value(),
        max_retries=1,
    )
    timeout = settings.provider_timeout_seconds
    embeddings.client = budgeted_bailian_client(
        embeddings.client.call, budget, request_timeout=timeout
    )
    return LangchainEmbedding(
        embeddings,
        model_name=settings.bailian_embedding_model,
        embed_batch_size=settings.embedding_batch_size,
    )


def create_qdrant_client(settings: Settings) -> AsyncQdrantClient:
    return AsyncQdrantClient(
        url=str(settings.qdrant_url).rstrip("/"),
        timeout=settings.qdrant_timeout_seconds,
    )
