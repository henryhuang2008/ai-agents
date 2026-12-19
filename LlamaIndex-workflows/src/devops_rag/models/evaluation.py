from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from devops_rag.models.queries import AnswerStatus, QueryRequest, QueryResponse

type CaseKind = Literal["answerable", "ambiguous", "out_of_corpus"]


class EvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    category: str = Field(min_length=1)
    kind: CaseKind
    request: QueryRequest
    expected_document_ids: list[str]

    @model_validator(mode="after")
    def validate_expectations(self) -> Self:
        if (self.kind == "answerable") != bool(self.expected_document_ids):
            raise ValueError("Only answerable cases require expected source IDs.")
        if len(self.expected_document_ids) != len(set(self.expected_document_ids)):
            raise ValueError("Expected source IDs must be unique.")
        return self

    @property
    def expected_status(self) -> AnswerStatus:
        return "answered" if self.kind == "answerable" else "insufficient_evidence"


class EvaluationDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questions: list[EvaluationCase] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_ids(self) -> Self:
        if len({case.id for case in self.questions}) != len(self.questions):
            raise ValueError("Evaluation question IDs must be unique.")
        return self


class EvaluationHit(BaseModel):
    document_id: str
    chunk_id: str
    score: float
    rerank_score: float | None = None


class GroundednessAssessment(BaseModel):
    grounded: bool
    unsupported_claims: list[str]

    @model_validator(mode="after")
    def validate_claims(self) -> Self:
        if self.grounded == bool(self.unsupported_claims):
            raise ValueError(
                "Groundedness must agree with the list of unsupported claims."
            )
        return self


class CitationValidity(BaseModel):
    valid: int = Field(ge=0)
    total: int = Field(ge=0)


class EvaluationCaseResult(BaseModel):
    case_id: str
    question: str
    expected_status: AnswerStatus
    expected_document_ids: list[str]
    dense_hits: list[EvaluationHit]
    improved_hits: list[EvaluationHit]
    dense_recall_at_5: float | None
    improved_recall_at_5: float | None
    response: QueryResponse
    citation_validity: CitationValidity
    groundedness: GroundednessAssessment | None
    groundedness_error: str | None = None
    latency_seconds: float = Field(ge=0)


class EvaluationMetrics(BaseModel):
    answerable_cases_evaluated: int = 0
    dense_recall_at_5: float | None = None
    improved_recall_at_5: float | None = None
    citation_reference_validity: float | None = None
    citations_checked: int = 0
    groundedness_rate: float | None = None
    grounded_answers_checked: int = 0
    status_accuracy: float | None = None
    mean_latency_seconds: float | None = None
    p95_latency_seconds: float | None = None


class EvaluationConfiguration(BaseModel):
    dense_collection: str
    improved_collection: str
    embedding_model: str
    rerank_model: str | None
    candidate_k: int
    top_k: int


class EvaluationTargets(BaseModel):
    recall: float
    citation_reference_validity: float
    recall_met: bool | None = None
    citation_validity_met: bool | None = None


class EvaluationReport(BaseModel):
    status: Literal["completed", "blocked", "limited"]
    recorded_at: datetime
    dataset_count: int
    cases_completed: int
    configuration: EvaluationConfiguration
    targets: EvaluationTargets
    bailian_request_budget: int | None = None
    bailian_requests_used: int = 0
    blocked_case_id: str | None = None
    error: str | None = None
    metrics: EvaluationMetrics
    results: list[EvaluationCaseResult]
