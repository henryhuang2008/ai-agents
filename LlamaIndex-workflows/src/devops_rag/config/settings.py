from typing import Literal, Self

from pydantic import Field, HttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    deepseek_api_key: SecretStr | None = None
    deepseek_model: str = "deepseek-chat"
    dashscope_api_key: SecretStr | None = None
    bailian_embedding_model: str = "text-embedding-v4"
    bailian_rerank_model: str = "gte-rerank-v2"
    bailian_endpoint: HttpUrl = HttpUrl("https://dashscope.aliyuncs.com/api/v1")
    embedding_dimensions: int = Field(default=1024, gt=0)
    embedding_batch_size: int = Field(default=10, ge=1, le=10)
    chunk_size_tokens: int = Field(default=512, ge=32)
    chunk_overlap_tokens: int = Field(default=64, ge=0)
    qdrant_url: HttpUrl = HttpUrl("http://localhost:6333")
    qdrant_collection: str = "devops_incidents"
    qdrant_hybrid_collection: str = "devops_incidents_hybrid"
    retrieval_mode: Literal["dense", "hybrid"] = "hybrid"
    retrieval_candidate_k: int = Field(default=12, ge=1, le=50)
    retrieval_top_k: int = Field(default=5, ge=1, le=20)
    retrieval_min_score: float = Field(default=0.45, ge=-1, le=1)
    rerank_enabled: bool = True
    rerank_min_score: float = Field(default=0.15, ge=0, le=1)
    provider_timeout_seconds: float = Field(default=30, gt=0)
    qdrant_timeout_seconds: int = Field(default=5, gt=0)
    workflow_timeout_seconds: float = Field(default=120, gt=0)
    max_query_rewrites: int = Field(default=2, ge=0)

    @property
    def active_collection(self) -> str:
        return (
            self.qdrant_hybrid_collection
            if self.retrieval_mode == "hybrid"
            else self.qdrant_collection
        )

    @model_validator(mode="after")
    def validate_chunk_overlap(self) -> Self:
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("Chunk overlap must be smaller than chunk size.")
        return self

    @model_validator(mode="after")
    def validate_retrieval_counts(self) -> Self:
        if self.retrieval_candidate_k < self.retrieval_top_k:
            raise ValueError(
                "Retrieval candidate count must cover the final result count."
            )
        return self
