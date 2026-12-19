import re
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

type AnswerStatus = Literal["answered", "insufficient_evidence"]


class QueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=4000)
    kubernetes_version: str | None = Field(default=None, max_length=32)
    incident_context: str | None = Field(default=None, max_length=8000)

    @field_validator("kubernetes_version")
    @classmethod
    def normalize_version(cls, value: str | None) -> str | None:
        if value is None:
            return None
        match = re.fullmatch(r"v?(\d+\.\d+)(?:\.\d+)?", value)
        if match is None:
            raise ValueError(
                "Kubernetes version must be a major.minor or patch version."
            )
        return match.group(1)


class Citation(BaseModel):
    id: int = Field(gt=0)
    chunk_id: str
    document_id: str
    title: str
    source_url: str
    excerpt: str
    score: float
    rerank_score: float | None = None


class QueryResponse(BaseModel):
    status: AnswerStatus
    answer: str = Field(min_length=1)
    citations: list[Citation] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    retrieval_attempts: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        if self.status == "answered" and not self.citations:
            raise ValueError("An answered response requires citations.")
        if self.status == "insufficient_evidence" and not self.follow_up_questions:
            raise ValueError(
                "An insufficient-evidence response requires follow-up questions."
            )
        return self


class QueryErrorResponse(BaseModel):
    detail: str


class EvidenceAssessment(BaseModel):
    supported: bool
    follow_up_questions: list[str] = Field(max_length=3)


class GroundedStatement(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1)
    citation_ids: list[str] = Field(min_length=1)


class DraftAnswer(BaseModel):
    statements: list[GroundedStatement]


class RewrittenQuery(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    search_text: str | None = Field(max_length=8000)
