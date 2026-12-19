from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from requests.exceptions import RequestException

from devops_rag.config import Settings
from devops_rag.lib.providers import (
    BailianRequestBudget,
    ProviderError,
    ProviderOutputError,
    _require_api_key,
    budgeted_bailian_client,
)

if TYPE_CHECKING:
    from langchain_community.document_compressors.dashscope_rerank import (
        DashScopeRerank,
    )


class RerankHit(BaseModel):
    index: int = Field(ge=0)
    relevance_score: float = Field(ge=0, le=1, allow_inf_nan=False)


def _checked_call(request_timeout: float, **kwargs: Any) -> Any:
    import dashscope

    response = dashscope.TextReRank.call(request_timeout=request_timeout, **kwargs)
    if response.status_code != 200:
        raise ProviderError(f"Bailian rerank request failed: {response.code}")
    return response


def create_reranker(
    settings: Settings, budget: BailianRequestBudget | None = None
) -> DashScopeRerank:
    import dashscope
    from langchain_community.document_compressors.dashscope_rerank import (
        DashScopeRerank,
    )

    key = _require_api_key(settings.dashscope_api_key, "DASHSCOPE_API_KEY")
    dashscope.base_http_api_url = str(settings.bailian_endpoint).rstrip("/")
    client = budgeted_bailian_client(
        _checked_call,
        budget,
        request_timeout=settings.provider_timeout_seconds,
    )
    return DashScopeRerank(
        client=client,
        api_key=key.get_secret_value(),
        model=settings.bailian_rerank_model,
        top_n=settings.retrieval_top_k,
    )


def _validate_hits(result: object, count: int, top_k: int) -> list[RerankHit]:
    try:
        hits = TypeAdapter(list[RerankHit]).validate_python(result)
    except ValidationError as error:
        raise ProviderOutputError(
            "Bailian returned invalid reranking results."
        ) from error
    indices = {hit.index for hit in hits}
    if len(hits) != min(count, top_k) or len(indices) != len(hits):
        raise ProviderOutputError("Bailian returned incomplete reranking results.")
    if any(index >= count for index in indices):
        raise ProviderOutputError("Bailian returned an unknown document index.")
    return sorted(hits, key=lambda hit: (-hit.relevance_score, hit.index))


async def rerank_documents(
    client: DashScopeRerank,
    query: str,
    documents: list[str],
    top_k: int,
) -> list[RerankHit]:
    if not documents:
        return []
    try:
        result = await asyncio.to_thread(
            client.rerank, documents, query, top_n=min(top_k, len(documents))
        )
    except (ValueError, RequestException, TimeoutError) as error:
        raise ProviderError(f"Bailian rerank failed: {type(error).__name__}") from error
    return _validate_hits(result, len(documents), top_k)
