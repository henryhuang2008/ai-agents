from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
from llama_index.core.base.embeddings.base import BaseEmbedding
from pydantic import HttpUrl
from qdrant_client import AsyncQdrantClient
from workflows import Context

from devops_rag.config import Settings
from devops_rag.lib.embeddings import embed_query
from devops_rag.lib.providers import (
    ProviderError,
    create_chat_model,
    create_embeddings,
    create_qdrant_client,
)
from devops_rag.models.queries import QueryRequest, QueryResponse
from devops_rag.models.retrieval import RetrievedChunk
from devops_rag.repositories.vector_repository import (
    VectorRepository,
    VectorStorageError,
)
from devops_rag.services.query_service import QueryService
from devops_rag.services.workflows.events import (
    IncidentStartEvent,
    IncidentStopEvent,
    QueryState,
)
from devops_rag.services.workflows.incident_workflow import IncidentWorkflow

type IsolatedIndex = tuple[Settings, AsyncQdrantClient, VectorRepository]


@dataclass(slots=True)
class LiveQuery:
    settings: Settings
    service: QueryService
    repository: VectorRepository
    embeddings: BaseEmbedding

    async def retrieve(self, request: QueryRequest) -> list[RetrievedChunk]:
        text = request.question
        if request.incident_context:
            text = f"{text}\nIncident context: {request.incident_context}"
        vector = await embed_query(
            self.embeddings, text, self.settings.embedding_dimensions
        )
        return await self.repository.search(
            vector,
            self.settings.retrieval_candidate_k,
            embedding_model=self.settings.bailian_embedding_model,
            kubernetes_version=request.kubernetes_version,
            query_text=text if self.settings.retrieval_mode == "hybrid" else None,
        )


@pytest.fixture
async def live_query() -> AsyncIterator[LiveQuery]:
    settings = Settings()
    embeddings = create_embeddings(settings)
    client = create_qdrant_client(settings)
    repository = VectorRepository(client, settings.active_collection)
    service = QueryService(
        settings, repository, embeddings, create_chat_model(settings)
    )
    try:
        yield LiveQuery(settings, service, repository, embeddings)
    finally:
        await client.close()


def _assert_citations(response: QueryResponse, chunks: list[RetrievedChunk]) -> None:
    assert response.status == "answered" and response.citations
    by_id = {chunk.metadata.chunk_id: chunk for chunk in chunks}
    for citation in response.citations:
        assert citation.chunk_id in by_id
        actual = by_id[citation.chunk_id]
        assert citation.excerpt == actual.text
        assert citation.title == actual.metadata.title
        assert citation.source_url == actual.metadata.source_url
        assert f"[{citation.id}]" in response.answer


@pytest.mark.live
async def test_oomkilled_query_returns_real_citations(live_query: LiveQuery) -> None:
    request = QueryRequest(
        question="How do I diagnose OOMKilled Kubernetes pods after deployment?",
        kubernetes_version="1.35",
    )
    response = await live_query.service.query(request)
    _assert_citations(response, await live_query.retrieve(request))
    assert "kubectl" in response.answer.lower()
    assert response.retrieval_attempts == 1
    assert all(citation.rerank_score is not None for citation in response.citations)
    assert any(
        citation.document_id == "runbook-oomkilled" for citation in response.citations
    )


@pytest.mark.live
async def test_unrelated_question_requests_details(live_query: LiveQuery) -> None:
    response = await live_query.service.query(
        QueryRequest(question="What is the recipe for a chocolate cake?")
    )
    assert response.status == "insufficient_evidence"
    assert response.follow_up_questions and not response.citations
    assert response.retrieval_attempts <= live_query.settings.max_query_rewrites + 1


@pytest.mark.live
async def test_concurrent_queries_keep_evidence_independent(
    live_query: LiveQuery,
) -> None:
    first = QueryRequest(
        question="How do I diagnose Kubernetes ImagePullBackOff?",
        kubernetes_version="1.35",
    )
    second = QueryRequest(
        question="How do I troubleshoot DNS and service connectivity in Kubernetes?",
        kubernetes_version="1.35",
    )
    responses = await asyncio.gather(
        live_query.service.query(first), live_query.service.query(second)
    )
    evidence = await asyncio.gather(
        live_query.retrieve(first), live_query.retrieve(second)
    )
    for response, chunks in zip(responses, evidence, strict=True):
        _assert_citations(response, chunks)
    assert {citation.document_id for citation in responses[0].citations} != {
        citation.document_id for citation in responses[1].citations
    }


@pytest.mark.live
async def test_empty_collection_requests_details(isolated_index: IsolatedIndex) -> None:
    settings, _, repository = isolated_index
    settings = settings.model_copy(update={"max_query_rewrites": 0})
    await repository.ensure_collection(
        settings.embedding_dimensions,
        settings.bailian_embedding_model,
        hybrid=True,
    )
    service = QueryService(
        settings, repository, create_embeddings(settings), create_chat_model(settings)
    )
    response = await service.query(
        QueryRequest(question="Why are my Kubernetes pods pending?")
    )
    assert response.status == "insufficient_evidence" and response.follow_up_questions
    assert not response.citations
    assert response.retrieval_attempts == 1


async def _run_empty_workflow(
    settings: Settings,
    repository: VectorRepository,
    request: QueryRequest,
) -> tuple[IncidentStopEvent, QueryState]:
    await repository.ensure_collection(
        settings.embedding_dimensions, settings.bailian_embedding_model, hybrid=True
    )
    workflow = IncidentWorkflow(
        settings, repository, create_embeddings(settings), create_chat_model(settings)
    )
    ctx = Context(workflow)
    result = await workflow.run(
        ctx=ctx, start_event=IncidentStartEvent(request=request)
    )
    assert isinstance(result, IncidentStopEvent)
    return result, QueryState.model_validate(await ctx.store.get_state())


@pytest.mark.live
async def test_weak_evidence_rewrites_and_respects_limit(
    isolated_index: IsolatedIndex,
) -> None:
    settings, _, repository = isolated_index
    settings = settings.model_copy(update={"max_query_rewrites": 1})
    request = QueryRequest(
        question="How can I diagnose a pod stuck Pending?",
        incident_context="The cluster runs Kubernetes 1.35.",
    )
    result, state = await _run_empty_workflow(settings, repository, request)
    assert result.response.status == "insufficient_evidence"
    assert result.response.retrieval_attempts == state.retrieval_attempts == 2
    assert len(state.search_texts) == 2
    assert state.effective_version is None
    assert state.request == request


@pytest.mark.live
async def test_real_deepseek_provider_error() -> None:
    settings = Settings(deepseek_model="invalid-model-for-provider-error-test")
    client = create_qdrant_client(settings)
    service = QueryService(
        settings,
        VectorRepository(client, settings.active_collection),
        create_embeddings(settings),
        create_chat_model(settings),
    )
    try:
        with pytest.raises(ProviderError, match="DeepSeek request failed"):
            await service.query(
                QueryRequest(question="How can I diagnose OOMKilled Kubernetes pods?")
            )
    finally:
        await client.close()


@pytest.mark.live
async def test_real_storage_failure_propagates() -> None:
    settings = Settings(
        qdrant_url=HttpUrl("http://127.0.0.1:1"), qdrant_timeout_seconds=1
    )
    client = create_qdrant_client(settings)
    service = QueryService(
        settings,
        VectorRepository(client, settings.active_collection),
        create_embeddings(settings),
        create_chat_model(settings),
    )
    try:
        with pytest.raises(
            VectorStorageError, match="Cannot inspect Qdrant collection"
        ):
            await service.query(
                QueryRequest(question="Why are my Kubernetes pods pending?")
            )
    finally:
        await client.close()
