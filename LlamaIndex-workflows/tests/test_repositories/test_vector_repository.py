import pytest
from qdrant_client import AsyncQdrantClient

from devops_rag.config import Settings
from devops_rag.dependencies import create_qdrant_client
from devops_rag.lib.embeddings import embed_query
from devops_rag.lib.providers import create_embeddings
from devops_rag.models.retrieval import RetrievedChunk
from devops_rag.repositories.vector_repository import (
    VectorRepository,
    VectorStorageError,
)

type IsolatedIndex = tuple[Settings, AsyncQdrantClient, VectorRepository]


@pytest.mark.live
async def test_qdrant_readiness() -> None:
    settings = Settings()
    client = create_qdrant_client(settings)
    try:
        assert await VectorRepository(client, settings.qdrant_collection).is_ready()
    finally:
        await client.close()


@pytest.mark.live
async def test_collection_rejects_incompatible_configuration(
    isolated_index: IsolatedIndex,
) -> None:
    settings, _, repository = isolated_index
    await repository.ensure_collection(
        settings.embedding_dimensions, settings.bailian_embedding_model
    )
    with pytest.raises(VectorStorageError, match="incompatible vector dimensions"):
        await repository.ensure_collection(
            settings.embedding_dimensions + 1, settings.bailian_embedding_model
        )
    with pytest.raises(VectorStorageError, match="incompatible embedding model"):
        await repository.ensure_collection(
            settings.embedding_dimensions, "another-embedding-model"
        )
    with pytest.raises(VectorStorageError, match="sparse vector"):
        await repository.ensure_collection(
            settings.embedding_dimensions,
            settings.bailian_embedding_model,
            hybrid=True,
        )


async def _search_versions(
    settings: Settings,
    vector: list[float],
    query_text: str | None = None,
) -> tuple[list[RetrievedChunk], list[RetrievedChunk]]:
    client = create_qdrant_client(settings)
    collection = (
        settings.active_collection if query_text else settings.qdrant_collection
    )
    repository = VectorRepository(client, collection)
    try:
        results = [
            await repository.search(
                vector,
                5,
                embedding_model=settings.bailian_embedding_model,
                kubernetes_version=version,
                query_text=query_text,
            )
            for version in ("1.35", "1.99")
        ]
        return results[0], results[1]
    finally:
        await client.close()


@pytest.mark.live
async def test_dense_search_filters_versioned_documentation() -> None:
    settings = Settings()
    vector = await embed_query(
        create_embeddings(settings),
        "Why are pods OOMKilled?",
        settings.embedding_dimensions,
    )
    matching, other = await _search_versions(settings, vector)
    assert any(chunk.metadata.kubernetes_version == "1.35" for chunk in matching)
    assert other and all(chunk.metadata.source_type == "runbook" for chunk in other)
    assert all(chunk.metadata.kubernetes_version is None for chunk in other)


@pytest.mark.live
async def test_hybrid_search_filters_versioned_documentation() -> None:
    settings = Settings()
    text = "Why are pods OOMKilled?"
    vector = await embed_query(
        create_embeddings(settings), text, settings.embedding_dimensions
    )
    matching, other = await _search_versions(settings, vector, text)
    assert any(chunk.metadata.kubernetes_version == "1.35" for chunk in matching)
    assert other and all(chunk.metadata.source_type == "runbook" for chunk in other)
    assert all(chunk.metadata.kubernetes_version is None for chunk in other)
