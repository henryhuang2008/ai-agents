from __future__ import annotations

import asyncio
from math import isfinite
from typing import TYPE_CHECKING

from requests.exceptions import RequestException
from workflows import Context, Workflow, step

from devops_rag.config import Settings
from devops_rag.lib.providers import ProviderError
from devops_rag.models.documents import (
    DocumentChunk,
    DocumentResult,
    EmbeddedChunk,
    IngestionReport,
)
from devops_rag.repositories.source_repository import SourceError, SourceRepository
from devops_rag.repositories.vector_repository import (
    VectorRepository,
    VectorStorageError,
)
from devops_rag.services.document_chunker import DocumentChunker
from devops_rag.services.workflows.ingestion_events import (
    ChunksEmbeddedEvent,
    ChunksPreparedEvent,
    DocumentLoadedEvent,
    IndexPlanEvent,
    IngestionStartEvent,
    IngestionState,
    IngestionStopEvent,
    ManifestLoadedEvent,
    NextSourceEvent,
    SourceFinishedEvent,
)

if TYPE_CHECKING:
    from llama_index.core.base.embeddings.base import BaseEmbedding


class EmbeddingError(RuntimeError):
    pass


def _failed_source(document_id: str, error: str) -> SourceFinishedEvent:
    return SourceFinishedEvent(
        result=DocumentResult(document_id, "failed", error=error)
    )


def _next_source(state: IngestionState) -> NextSourceEvent | IngestionStopEvent:
    next_index = len(state.results)
    if next_index == len(state.sources):
        return IngestionStopEvent(report=IngestionReport(state.results))
    return NextSourceEvent(base_dir=state.base_dir, source=state.sources[next_index])


class IngestionWorkflow(Workflow):
    def __init__(
        self,
        settings: Settings,
        sources: SourceRepository,
        vectors: VectorRepository,
        embeddings: BaseEmbedding,
    ) -> None:
        # A full manifest can exceed the incident query timeout.
        super().__init__(timeout=None)
        self._settings = settings
        self._sources = sources
        self._vectors = vectors
        self._embeddings = embeddings
        self._chunker = DocumentChunker(settings)

    @step
    async def load_manifest(self, ev: IngestionStartEvent) -> ManifestLoadedEvent:
        manifest = await asyncio.to_thread(
            self._sources.load_manifest, ev.manifest_path
        )
        return ManifestLoadedEvent(
            manifest=manifest, base_dir=ev.manifest_path.resolve().parent
        )

    @step
    async def prepare_collection(
        self, ctx: Context[IngestionState], ev: ManifestLoadedEvent
    ) -> NextSourceEvent | IngestionStopEvent:
        state = IngestionState(base_dir=ev.base_dir, sources=ev.manifest.sources)
        if not state.sources:
            return IngestionStopEvent(report=IngestionReport())
        try:
            await self._vectors.ensure_collection(
                self._settings.embedding_dimensions,
                self._settings.bailian_embedding_model,
                hybrid=self._settings.retrieval_mode == "hybrid",
            )
        except VectorStorageError as error:
            report = IngestionReport(
                [
                    DocumentResult(source.document_id, "failed", error=str(error))
                    for source in state.sources
                ]
            )
            return IngestionStopEvent(report=report)
        await ctx.store.set_state(state)
        return _next_source(state)

    @step
    async def load_document(
        self, ev: NextSourceEvent
    ) -> DocumentLoadedEvent | SourceFinishedEvent:
        try:
            document = await asyncio.to_thread(
                self._sources.load_document, ev.base_dir, ev.source
            )
        except SourceError as error:
            return _failed_source(ev.source.document_id, str(error))
        return DocumentLoadedEvent(document=document)

    @step
    async def split_document(
        self, ev: DocumentLoadedEvent
    ) -> ChunksPreparedEvent | SourceFinishedEvent:
        document_id = ev.document.source.document_id
        try:
            chunks = await asyncio.to_thread(self._chunker.split, ev.document)
        except (OSError, ValueError) as error:
            return _failed_source(document_id, f"Cannot chunk {document_id}: {error}")
        if not chunks:
            return _failed_source(
                document_id, f"Document {document_id} contains no indexable text."
            )
        return ChunksPreparedEvent(document_id=document_id, chunks=chunks)

    @step
    async def detect_changes(
        self, ev: ChunksPreparedEvent
    ) -> IndexPlanEvent | SourceFinishedEvent:
        try:
            existing = await self._vectors.document_point_ids(ev.document_id)
        except VectorStorageError as error:
            return _failed_source(ev.document_id, str(error))
        expected = {chunk.metadata.chunk_id for chunk in ev.chunks}
        missing = [
            chunk for chunk in ev.chunks if chunk.metadata.chunk_id not in existing
        ]
        obsolete = existing - expected
        if not missing and not obsolete:
            return SourceFinishedEvent(
                result=DocumentResult(ev.document_id, "skipped", len(ev.chunks))
            )
        return IndexPlanEvent(
            document_id=ev.document_id,
            chunk_count=len(ev.chunks),
            missing=missing,
            obsolete_ids=obsolete,
        )

    @step
    async def embed_changes(
        self, ev: IndexPlanEvent
    ) -> ChunksEmbeddedEvent | SourceFinishedEvent:
        try:
            embedded = await self._embed(ev.missing) if ev.missing else []
        except (EmbeddingError, ProviderError) as error:
            return _failed_source(ev.document_id, str(error))
        return ChunksEmbeddedEvent(
            document_id=ev.document_id,
            chunk_count=ev.chunk_count,
            embedded=embedded,
            obsolete_ids=ev.obsolete_ids,
        )

    @step
    async def persist_chunks(self, ev: ChunksEmbeddedEvent) -> SourceFinishedEvent:
        if ev.embedded:
            try:
                await self._vectors.upsert_chunks(
                    ev.embedded, hybrid=self._settings.retrieval_mode == "hybrid"
                )
            except VectorStorageError as error:
                return _failed_source(ev.document_id, str(error))
        if ev.obsolete_ids:
            try:
                await self._vectors.delete_points(ev.obsolete_ids)
            except VectorStorageError as error:
                return _failed_source(ev.document_id, str(error))
        return SourceFinishedEvent(
            result=DocumentResult(ev.document_id, "indexed", ev.chunk_count)
        )

    @step
    async def collect_result(
        self, ctx: Context[IngestionState], ev: SourceFinishedEvent
    ) -> NextSourceEvent | IngestionStopEvent:
        async with ctx.store.edit_state() as state:
            state.results.append(ev.result)
        return _next_source(await ctx.store.get_state())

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
