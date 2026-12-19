from pydantic import BaseModel, Field
from workflows.events import Event, StartEvent, StopEvent

from devops_rag.models.queries import DraftAnswer, QueryRequest, QueryResponse
from devops_rag.models.retrieval import RetrievedChunk


class QueryState(BaseModel):
    request: QueryRequest | None = None
    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)
    answer_evidence: list[RetrievedChunk] = Field(default_factory=list)
    initial_query_vector: list[float] = Field(default_factory=list)
    initial_ranked_chunks: list[RetrievedChunk] = Field(default_factory=list)
    initial_version: str | None = None
    search_texts: list[str] = Field(default_factory=list)
    retrieval_attempts: int = 0
    effective_version: str | None = None
    version_locked: bool = False


class IncidentStartEvent(StartEvent):
    request: QueryRequest


class PreparedQueryEvent(Event):
    search_text: str
    kubernetes_version: str | None


class RetrievedEvidenceEvent(Event):
    chunks: list[RetrievedChunk]


class RankedEvidenceEvent(Event):
    chunks: list[RetrievedChunk]


class SufficientEvidenceEvent(Event):
    chunks: list[RetrievedChunk]


class InsufficientEvidenceEvent(Event):
    follow_up_questions: list[str] = Field(default_factory=list)


class RewriteQueryEvent(Event):
    reason: str
    follow_up_questions: list[str] = Field(default_factory=list)


class GeneratedAnswerEvent(Event):
    draft: DraftAnswer
    chunks: list[RetrievedChunk]


class IncidentStopEvent(StopEvent):
    response: QueryResponse
