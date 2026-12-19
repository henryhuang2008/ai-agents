import pytest

from devops_rag.config import Settings
from devops_rag.lib.providers import create_embeddings, create_qdrant_client
from devops_rag.repositories.vector_repository import VectorRepository
from devops_rag.services.retrieval_service import RetrievalService


@pytest.mark.live
async def test_hybrid_reranking_recovers_exact_endpoint_selector() -> None:
    settings = Settings()
    client = create_qdrant_client(settings)
    repository = VectorRepository(client, settings.active_collection)
    service = RetrievalService(settings, repository, create_embeddings(settings))
    query = "k8s.io/service-name=hostnames"
    try:
        candidates = await service.retrieve(query, "1.35")
        ranked = await service.rank(query, candidates)
    finally:
        await client.close()
    assert any(query in chunk.text for chunk in candidates[:5])
    assert ranked[0].metadata.document_id == "k8s-debug-service"
    assert query in ranked[0].text
    assert ranked[0].rerank_score is not None
