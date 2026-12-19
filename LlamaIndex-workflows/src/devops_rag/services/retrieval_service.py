from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from devops_rag.config import Settings
from devops_rag.lib.embeddings import embed_query
from devops_rag.lib.reranking import create_reranker, rerank_documents
from devops_rag.models.retrieval import RetrievalBatch, RetrievedChunk
from devops_rag.repositories.vector_repository import VectorRepository

if TYPE_CHECKING:
    from langchain_community.document_compressors.dashscope_rerank import (
        DashScopeRerank,
    )
    from llama_index.core.base.embeddings.base import BaseEmbedding


class RetrievalService:
    def __init__(
        self,
        settings: Settings,
        repository: VectorRepository,
        embeddings: BaseEmbedding,
        reranker: DashScopeRerank | None = None,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._embeddings = embeddings
        self._reranker = (
            (reranker or create_reranker(settings)) if settings.rerank_enabled else None
        )

    async def retrieve(self, text: str, version: str | None) -> list[RetrievedChunk]:
        return (await self.retrieve_with_vector(text, version)).chunks

    async def retrieve_with_vector(
        self, text: str, version: str | None
    ) -> RetrievalBatch:
        vector = await embed_query(
            self._embeddings, text, self._settings.embedding_dimensions
        )
        chunks = await self._repository.search(
            vector,
            self._settings.retrieval_candidate_k,
            embedding_model=self._settings.bailian_embedding_model,
            kubernetes_version=version,
            query_text=text if self._settings.retrieval_mode == "hybrid" else None,
        )
        return RetrievalBatch(query_vector=vector, chunks=chunks)

    async def rank(
        self, text: str, chunks: list[RetrievedChunk]
    ) -> list[RetrievedChunk]:
        if self._reranker is None:
            return chunks[: self._settings.retrieval_top_k]
        hits = await rerank_documents(
            self._reranker,
            text,
            [chunk.text for chunk in chunks],
            self._settings.retrieval_top_k,
        )
        return [
            replace(chunks[hit.index], rerank_score=hit.relevance_score) for hit in hits
        ]

    def eligible(self, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        if self._reranker is not None:
            return [
                chunk
                for chunk in chunks
                if chunk.rerank_score is not None
                and chunk.rerank_score >= self._settings.rerank_min_score
            ]
        if self._settings.retrieval_mode == "dense":
            return [
                chunk
                for chunk in chunks
                if chunk.score >= self._settings.retrieval_min_score
            ]
        return chunks
