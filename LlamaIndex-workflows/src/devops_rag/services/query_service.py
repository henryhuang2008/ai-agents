from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from workflows import Context
from workflows.errors import WorkflowRuntimeError, WorkflowTimeoutError

from devops_rag.config import Settings
from devops_rag.models.queries import QueryRequest, QueryResponse
from devops_rag.models.retrieval import RetrievedChunk
from devops_rag.repositories.vector_repository import VectorRepository
from devops_rag.services.workflows.events import (
    IncidentStartEvent,
    IncidentStopEvent,
    QueryState,
)
from devops_rag.services.workflows.incident_workflow import IncidentWorkflow

if TYPE_CHECKING:
    from langchain_community.document_compressors.dashscope_rerank import (
        DashScopeRerank,
    )
    from langchain_deepseek import ChatDeepSeek
    from llama_index.core.base.embeddings.base import BaseEmbedding


class QueryExecutionError(RuntimeError):
    pass


class QueryTimeoutError(QueryExecutionError):
    pass


@dataclass(slots=True, frozen=True)
class QueryRun:
    response: QueryResponse
    answer_evidence: list[RetrievedChunk]
    initial_query_vector: list[float] = field(default_factory=list)
    initial_ranked_chunks: list[RetrievedChunk] = field(default_factory=list)
    initial_version: str | None = None


class QueryService:
    def __init__(
        self,
        settings: Settings,
        repository: VectorRepository,
        embeddings: BaseEmbedding,
        chat: ChatDeepSeek,
        reranker: DashScopeRerank | None = None,
    ) -> None:
        self._workflow = IncidentWorkflow(
            settings, repository, embeddings, chat, reranker
        )

    async def query(self, request: QueryRequest) -> QueryResponse:
        return (await self.query_with_trace(request)).response

    async def query_with_trace(self, request: QueryRequest) -> QueryRun:
        context = Context(self._workflow)
        result = await self._run_workflow(context, request)
        state = QueryState.model_validate(await context.store.get_state())
        return QueryRun(
            response=result.response,
            answer_evidence=state.answer_evidence,
            initial_query_vector=state.initial_query_vector,
            initial_ranked_chunks=state.initial_ranked_chunks,
            initial_version=state.initial_version,
        )

    async def _run_workflow(
        self, context: Context, request: QueryRequest
    ) -> IncidentStopEvent:
        try:
            result = await self._workflow.run(
                ctx=context,
                start_event=IncidentStartEvent(request=request),
            )
        except WorkflowTimeoutError as error:
            raise QueryTimeoutError(
                "Incident investigation exceeded its timeout."
            ) from error
        except WorkflowRuntimeError as error:
            raise QueryExecutionError(f"Incident workflow failed: {error}") from error
        if not isinstance(result, IncidentStopEvent):
            raise QueryExecutionError(
                "Incident workflow returned an unexpected result."
            )
        return result
