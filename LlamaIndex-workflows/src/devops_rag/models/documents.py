from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

type SourceType = Literal["documentation", "runbook", "incident"]
type DocumentStatus = Literal["indexed", "skipped", "failed"]


class SourceSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    document_id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")
    path: Path
    title: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    source_type: SourceType
    categories: list[str] = Field(min_length=1)
    kubernetes_version: str | None = None
    source_revision: str | None = None
    collected_at: date


class SourceManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sources: list[SourceSpec]

    @model_validator(mode="after")
    def validate_unique_ids(self) -> Self:
        ids = {source.document_id for source in self.sources}
        if len(ids) != len(self.sources):
            raise ValueError("Manifest contains duplicate document IDs.")
        return self


@dataclass(slots=True, frozen=True)
class SourceDocument:
    source: SourceSpec
    text: str
    content_hash: str


@dataclass(slots=True, frozen=True)
class ChunkMetadata:
    source: SourceSpec
    chunk_id: str
    content_hash: str
    index_hash: str
    embedding_model: str
    chunk_index: int
    indexed_at: datetime


@dataclass(slots=True, frozen=True)
class DocumentChunk:
    metadata: ChunkMetadata
    text: str


@dataclass(slots=True, frozen=True)
class EmbeddedChunk:
    chunk: DocumentChunk
    embedding: list[float]


@dataclass(slots=True, frozen=True)
class DocumentResult:
    document_id: str
    status: DocumentStatus
    chunks: int = 0
    error: str | None = None


@dataclass(slots=True)
class IngestionReport:
    results: list[DocumentResult] = field(default_factory=list)

    @property
    def indexed(self) -> int:
        return sum(result.status == "indexed" for result in self.results)

    @property
    def skipped(self) -> int:
        return sum(result.status == "skipped" for result in self.results)

    @property
    def failed(self) -> int:
        return sum(result.status == "failed" for result in self.results)

    @property
    def chunks(self) -> int:
        return sum(result.chunks for result in self.results)
