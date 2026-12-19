from dataclasses import dataclass

from pydantic import BaseModel, Field

from devops_rag.models.documents import SourceType


class StoredChunkMetadata(BaseModel):
    document_id: str = Field(min_length=1)
    chunk_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    source_type: SourceType
    categories: list[str]
    kubernetes_version: str | None = None


@dataclass(slots=True, frozen=True)
class RetrievedChunk:
    metadata: StoredChunkMetadata
    text: str
    score: float
    rerank_score: float | None = None


@dataclass(slots=True, frozen=True)
class RetrievalBatch:
    query_vector: list[float]
    chunks: list[RetrievedChunk]
