from pathlib import Path

from pydantic import BaseModel, Field
from workflows.events import Event, StartEvent, StopEvent

from devops_rag.models.documents import (
    DocumentChunk,
    DocumentResult,
    EmbeddedChunk,
    IngestionReport,
    SourceDocument,
    SourceManifest,
    SourceSpec,
)


class IngestionState(BaseModel):
    base_dir: Path = Path(".")
    sources: list[SourceSpec] = Field(default_factory=list)
    results: list[DocumentResult] = Field(default_factory=list)


class IngestionStartEvent(StartEvent):
    manifest_path: Path


class ManifestLoadedEvent(Event):
    base_dir: Path
    manifest: SourceManifest


class NextSourceEvent(Event):
    base_dir: Path
    source: SourceSpec


class DocumentLoadedEvent(Event):
    document: SourceDocument


class ChunksPreparedEvent(Event):
    document_id: str
    chunks: list[DocumentChunk]


class IndexPlanEvent(Event):
    document_id: str
    chunk_count: int
    missing: list[DocumentChunk]
    obsolete_ids: set[str]


class ChunksEmbeddedEvent(Event):
    document_id: str
    chunk_count: int
    embedded: list[EmbeddedChunk]
    obsolete_ids: set[str]


class SourceFinishedEvent(Event):
    result: DocumentResult


class IngestionStopEvent(StopEvent):
    report: IngestionReport
