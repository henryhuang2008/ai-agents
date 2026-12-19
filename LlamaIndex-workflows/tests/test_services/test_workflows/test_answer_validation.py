from uuid import uuid4

import pytest

from devops_rag.config import Settings
from devops_rag.lib.embeddings import embed_query
from devops_rag.lib.providers import create_embeddings, create_qdrant_client
from devops_rag.models.queries import DraftAnswer, GroundedStatement
from devops_rag.models.retrieval import RetrievedChunk
from devops_rag.repositories.vector_repository import VectorRepository
from devops_rag.services.workflows.answer_validation import validate_answer


async def _retrieve_chunk() -> list[RetrievedChunk]:
    settings = Settings()
    client = create_qdrant_client(settings)
    repository = VectorRepository(client, settings.qdrant_collection)
    vector = await embed_query(
        create_embeddings(settings),
        "Why are containers OOMKilled?",
        settings.embedding_dimensions,
    )
    try:
        return await repository.search(
            vector, 1, embedding_model=settings.bailian_embedding_model
        )
    finally:
        await client.close()


@pytest.mark.live
async def test_citation_validation_with_real_retrieved_chunk() -> None:
    chunks = await _retrieve_chunk()
    chunk = chunks[0]
    invalid = DraftAnswer(
        statements=[GroundedStatement(text=chunk.text, citation_ids=[str(uuid4())])]
    )
    assert validate_answer(invalid, chunks) is None
    valid = DraftAnswer(
        statements=[
            GroundedStatement(text=chunk.text, citation_ids=[chunk.metadata.chunk_id])
        ]
    )
    response = validate_answer(valid, chunks)
    assert response is not None and response.status == "answered"
    assert response.citations[0].excerpt == chunk.text
    assert response.citations[0].chunk_id == chunk.metadata.chunk_id
