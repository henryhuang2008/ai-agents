from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import Request

from devops_rag.config import Settings
from devops_rag.lib.providers import (
    BailianRequestBudget,
    close_chat_model,
    create_chat_model,
    create_embeddings,
    provider_keys_configured,
)
from devops_rag.lib.reranking import create_reranker
from devops_rag.repositories.vector_repository import VectorRepository
from devops_rag.services.health_service import HealthService
from devops_rag.services.query_service import QueryService


def get_health_service(request: Request) -> HealthService:
    return cast(HealthService, request.app.state.health_service)


def get_query_service(request: Request) -> QueryService | None:
    return cast(QueryService | None, request.app.state.query_service)


@asynccontextmanager
async def query_service_lifespan(
    settings: Settings,
    repository: VectorRepository,
    budget: BailianRequestBudget | None = None,
) -> AsyncIterator[QueryService | None]:
    if not provider_keys_configured(settings):
        yield None
        return
    embeddings = create_embeddings(settings, budget)
    reranker = create_reranker(settings, budget) if settings.rerank_enabled else None
    chat = create_chat_model(settings)
    try:
        yield QueryService(settings, repository, embeddings, chat, reranker)
    finally:
        await close_chat_model(chat)
