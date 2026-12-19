from __future__ import annotations

import asyncio
from math import isfinite
from pathlib import Path
from typing import TYPE_CHECKING

from requests.exceptions import RequestException

from devops_rag.config import Settings
from devops_rag.models.documents import (
    DocumentChunk,
    DocumentResult,
    EmbeddedChunk,
    IngestionReport,
    SourceDocument,
    SourceSpec,
)
from devops_rag.repositories.source_repository import SourceError, SourceRepository
from devops_rag.repositories.vector_repository import (
    VectorRepository,
    VectorStorageError,
)
from devops_rag.services.document_chunker import DocumentChunker

if TYPE_CHECKING:
    from llama_index.core.base.embeddings.base import BaseEmbedding


class EmbeddingError(RuntimeError):
    pass


class IngestionService:
    def __init__(
        self,
        settings: Settings,
        sources: SourceRepository,
        vectors: VectorRepository,
        embeddings: BaseEmbedding,
    ) -> None:
        self._settings = settings
        self._sources = sources
        self._vectors = vectors
        self._embeddings = embeddings
        self._chunker = DocumentChunker(settings)

    async def ingest(self, path: Path) -> IngestionReport:
        manifest = await asyncio.to_thread(self._sources.load_manifest, path)
        report = IngestionReport()
        if not manifest.sources:
            return report
        try:
            await self._vectors.ensure_collection(
                self._settings.embedding_dimensions,
                self._settings.bailian_embedding_model,
                hybrid=self._settings.retrieval_mode == "hybrid",
            )
        except VectorStorageError as error:
            return self._failed_report(manifest.sources, str(error))
        for source in manifest.sources:
            result = await self._ingest_source(path.resolve().parent, source)
            report.results.append(result)
        return report

    def _failed_report(self, sources: list[SourceSpec], error: str) -> IngestionReport:
        return IngestionReport(
            [
                DocumentResult(source.document_id, "failed", error=error)
                for source in sources
            ]
        )

    async def _ingest_source(self, base: Path, source: SourceSpec) -> DocumentResult:
        try:
            document = await asyncio.to_thread(
                self._sources.load_document, base, source
            )
        except SourceError as error:
            return DocumentResult(source.document_id, "failed", error=str(error))
        try:
            return await self._index_document(document)
        except (SourceError, EmbeddingError, VectorStorageError) as error:
            return DocumentResult(source.document_id, "failed", error=str(error))

    async def _index_document(self, document: SourceDocument) -> DocumentResult:
        chunks = await self._chunk_document(document)
        document_id = document.source.document_id
        if not chunks:
            raise SourceError(f"Document {document_id} contains no indexable text.")
        existing = await self._vectors.document_point_ids(document_id)
        expected = {chunk.metadata.chunk_id for chunk in chunks}
        missing = [chunk for chunk in chunks if chunk.metadata.chunk_id not in existing]
        if missing:
            await self._vectors.upsert_chunks(
                await self._embed(missing),
                hybrid=self._settings.retrieval_mode == "hybrid",
            )
        obsolete = existing - expected
        if obsolete:
            await self._vectors.delete_points(obsolete)
        status = "indexed" if missing or obsolete else "skipped"
        return DocumentResult(document_id, status, len(chunks))

    async def _chunk_document(self, document: SourceDocument) -> list[DocumentChunk]:
        try:
            return await asyncio.to_thread(self._chunker.split, document)
        except (OSError, ValueError) as error:
            raise SourceError(
                f"Cannot chunk {document.source.document_id}: {error}"
            ) from error

    async def _embed(self, chunks: list[DocumentChunk]) -> list[EmbeddedChunk]:
        try:
            vectors = await asyncio.to_thread(
                self._embeddings.get_text_embedding_batch,
                [chunk.text for chunk in chunks],
            )
        except (ValueError, RequestException, TimeoutError) as error:
            raise EmbeddingError(f"Bailian embedding failed: {error}") from error
        if len(vectors) != len(chunks):
            raise EmbeddingError("Bailian returned an unexpected number of embeddings.")
        for vector in vectors:
            self._validate_embedding(vector)
        return [
            EmbeddedChunk(chunk, vector)
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]

    def _validate_embedding(self, vector: list[float]) -> None:
        if len(vector) != self._settings.embedding_dimensions:
            raise EmbeddingError(
                f"Expected {self._settings.embedding_dimensions} embedding dimensions, "
                f"received {len(vector)}."
            )
        if not all(isfinite(value) for value in vector):
            raise EmbeddingError("Bailian returned a non-finite embedding value.")
