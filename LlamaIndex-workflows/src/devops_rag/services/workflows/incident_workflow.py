from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from workflows import Context, Workflow, step

from devops_rag.config import Settings
from devops_rag.config.prompts import (
    ANSWER_PROMPT,
    DEFAULT_FOLLOW_UP_QUESTIONS,
    EVIDENCE_PROMPT,
    INSUFFICIENT_ANSWER,
    REWRITE_PROMPT,
)
from devops_rag.lib.providers import ProviderOutputError
from devops_rag.lib.structured_chat import invoke_structured
from devops_rag.models.queries import (
    DraftAnswer,
    EvidenceAssessment,
    QueryRequest,
    QueryResponse,
    RewrittenQuery,
)
from devops_rag.models.retrieval import RetrievedChunk
from devops_rag.repositories.vector_repository import VectorRepository
from devops_rag.services.retrieval_service import RetrievalService
from devops_rag.services.workflows.answer_validation import validate_answer
from devops_rag.services.workflows.events import (
    GeneratedAnswerEvent,
    IncidentStartEvent,
    IncidentStopEvent,
    InsufficientEvidenceEvent,
    PreparedQueryEvent,
    QueryState,
    RankedEvidenceEvent,
    RetrievedEvidenceEvent,
    RewriteQueryEvent,
    SufficientEvidenceEvent,
)

if TYPE_CHECKING:
    from langchain_community.document_compressors.dashscope_rerank import (
        DashScopeRerank,
    )
    from langchain_deepseek import ChatDeepSeek
    from llama_index.core.base.embeddings.base import BaseEmbedding


def _evidence_item(chunk: RetrievedChunk) -> dict[str, object]:
    return {
        "chunk_id": chunk.metadata.chunk_id,
        "title": chunk.metadata.title,
        "source_url": chunk.metadata.source_url,
        "kubernetes_version": chunk.metadata.kubernetes_version,
        "score": chunk.score,
        "rerank_score": chunk.rerank_score,
        "text": chunk.text,
    }


def _evidence_prompt(request: QueryRequest, chunks: list[RetrievedChunk]) -> str:
    return json.dumps(
        {
            "question": request.question,
            "incident_context": request.incident_context,
            "kubernetes_version": request.kubernetes_version,
            "evidence": [_evidence_item(chunk) for chunk in chunks],
        },
        ensure_ascii=False,
    )


def _search_text(request: QueryRequest) -> str:
    text = request.question
    if request.incident_context:
        text = f"{text}\nIncident context: {request.incident_context}"
    return text


def _mentioned_version(text: str) -> str | None:
    match = re.search(
        r"\b(?:kubernetes|k8s)(?:\s+version)?\s+v?(\d+\.\d+)(?:\.\d+)?\b", text, re.I
    )
    return match.group(1) if match else None


def _version_policy(request: QueryRequest) -> tuple[str | None, bool]:
    explicit = request.kubernetes_version or _mentioned_version(request.question)
    if explicit:
        return explicit, True
    return _mentioned_version(request.incident_context or ""), False


def _merge_candidates(
    previous: list[RetrievedChunk], current: list[RetrievedChunk]
) -> list[RetrievedChunk]:
    merged = {chunk.metadata.chunk_id: chunk for chunk in previous}
    for chunk in current:
        existing = merged.get(chunk.metadata.chunk_id)
        if existing is None or chunk.score > existing.score:
            merged[chunk.metadata.chunk_id] = chunk
    return sorted(merged.values(), key=lambda chunk: -chunk.score)


def _rewrite_prompt(state: QueryState, request: QueryRequest, reason: str) -> str:
    return json.dumps(
        {
            "question": request.question,
            "incident_context": request.incident_context,
            "kubernetes_version": state.effective_version,
            "previous_searches": state.search_texts,
            "reason": reason,
            "previous_evidence": [
                {"title": chunk.metadata.title, "excerpt": chunk.text[:200]}
                for chunk in state.retrieved_chunks[:5]
            ],
        },
        ensure_ascii=False,
    )


def _normalized_search(text: str) -> str:
    return " ".join(text.casefold().split())


def _can_rewrite(attempts: int, max_rewrites: int) -> bool:
    return 0 < attempts <= max_rewrites


def _distinct_search(text: str | None, previous: list[str]) -> str | None:
    if not text or _normalized_search(text) in {
        _normalized_search(item) for item in previous
    }:
        return None
    return text


async def _request(ctx: Context[QueryState]) -> QueryRequest:
    state = await ctx.store.get_state()
    if state.request is None:
        raise RuntimeError("Workflow request context is missing.")
    return state.request


class IncidentWorkflow(Workflow):
    def __init__(
        self,
        settings: Settings,
        repository: VectorRepository,
        embeddings: BaseEmbedding,
        chat: ChatDeepSeek,
        reranker: DashScopeRerank | None = None,
    ) -> None:
        super().__init__(timeout=settings.workflow_timeout_seconds)
        self._settings = settings
        self._retrieval = RetrievalService(settings, repository, embeddings, reranker)
        self._chat = chat

    @step
    async def prepare_query(
        self,
        ctx: Context[QueryState],
        ev: IncidentStartEvent,
    ) -> PreparedQueryEvent:
        version, locked = _version_policy(ev.request)
        await ctx.store.set_state(
            QueryState(
                request=ev.request,
                effective_version=version,
                version_locked=locked,
            )
        )
        return PreparedQueryEvent(
            search_text=_search_text(ev.request),
            kubernetes_version=version,
        )

    @step
    async def retrieve(
        self,
        ctx: Context[QueryState],
        ev: PreparedQueryEvent,
    ) -> RetrievedEvidenceEvent:
        batch = await self._retrieval.retrieve_with_vector(
            ev.search_text, ev.kubernetes_version
        )
        async with ctx.store.edit_state() as state:
            if state.retrieval_attempts == 0:
                state.initial_query_vector = batch.query_vector
                state.initial_version = ev.kubernetes_version
            merged = _merge_candidates(state.retrieved_chunks, batch.chunks)
            state.retrieved_chunks = merged
            state.search_texts.append(ev.search_text)
            state.retrieval_attempts += 1
        return RetrievedEvidenceEvent(chunks=merged)

    @step
    async def rerank(
        self,
        ctx: Context[QueryState],
        ev: RetrievedEvidenceEvent,
    ) -> RankedEvidenceEvent:
        chunks = await self._retrieval.rank(
            _search_text(await _request(ctx)), ev.chunks
        )
        if (await ctx.store.get_state()).retrieval_attempts == 1:
            await ctx.store.set("initial_ranked_chunks", chunks)
        return RankedEvidenceEvent(chunks=chunks)

    @step
    async def assess_evidence(
        self,
        ctx: Context[QueryState],
        ev: RankedEvidenceEvent,
    ) -> SufficientEvidenceEvent | RewriteQueryEvent | InsufficientEvidenceEvent:
        chunks = self._retrieval.eligible(ev.chunks)
        if not chunks:
            return await self._retry_or_details(ctx, "No relevant evidence.", [])
        prompt = _evidence_prompt(await _request(ctx), chunks)
        try:
            assessment = await invoke_structured(
                self._chat, EvidenceAssessment, EVIDENCE_PROMPT, prompt
            )
        except ProviderOutputError:
            return await self._retry_or_details(ctx, "Invalid evidence assessment.", [])
        if assessment.supported:
            return SufficientEvidenceEvent(chunks=chunks)
        questions = assessment.follow_up_questions
        return await self._retry_or_details(ctx, "Insufficient evidence.", questions)

    async def _retry_or_details(
        self,
        ctx: Context[QueryState],
        reason: str,
        questions: list[str],
    ) -> RewriteQueryEvent | InsufficientEvidenceEvent:
        attempts = (await ctx.store.get_state()).retrieval_attempts
        if _can_rewrite(attempts, self._settings.max_query_rewrites):
            return RewriteQueryEvent(reason=reason, follow_up_questions=questions)
        return InsufficientEvidenceEvent(follow_up_questions=questions)

    @step
    async def rewrite_query(
        self,
        ctx: Context[QueryState],
        ev: RewriteQueryEvent,
    ) -> PreparedQueryEvent | InsufficientEvidenceEvent:
        state = await ctx.store.get_state()
        if not _can_rewrite(
            state.retrieval_attempts, self._settings.max_query_rewrites
        ):
            return InsufficientEvidenceEvent(follow_up_questions=ev.follow_up_questions)
        prompt = _rewrite_prompt(state, await _request(ctx), ev.reason)
        try:
            rewrite = await invoke_structured(
                self._chat, RewrittenQuery, REWRITE_PROMPT, prompt
            )
        except ProviderOutputError:
            return InsufficientEvidenceEvent(follow_up_questions=ev.follow_up_questions)
        text = _distinct_search(rewrite.search_text, state.search_texts)
        if text is None:
            return InsufficientEvidenceEvent(follow_up_questions=ev.follow_up_questions)
        version = state.effective_version if state.version_locked else None
        await ctx.store.set("effective_version", version)
        return PreparedQueryEvent(search_text=text, kubernetes_version=version)

    @step
    async def generate_answer(
        self,
        ctx: Context[QueryState],
        ev: SufficientEvidenceEvent,
    ) -> GeneratedAnswerEvent | InsufficientEvidenceEvent:
        await ctx.store.set("answer_evidence", ev.chunks)
        prompt = _evidence_prompt(await _request(ctx), ev.chunks)
        try:
            draft = await invoke_structured(
                self._chat, DraftAnswer, ANSWER_PROMPT, prompt
            )
        except ProviderOutputError:
            return InsufficientEvidenceEvent()
        return GeneratedAnswerEvent(draft=draft, chunks=ev.chunks)

    @step
    async def validate_citations(
        self,
        ctx: Context[QueryState],
        ev: GeneratedAnswerEvent,
    ) -> IncidentStopEvent | InsufficientEvidenceEvent:
        attempts = (await ctx.store.get_state()).retrieval_attempts
        response = validate_answer(ev.draft, ev.chunks, retrieval_attempts=attempts)
        if response is None:
            return InsufficientEvidenceEvent()
        return IncidentStopEvent(response=response)

    @step
    async def request_details(
        self, ctx: Context[QueryState], ev: InsufficientEvidenceEvent
    ) -> IncidentStopEvent:
        questions = [
            question.strip() for question in ev.follow_up_questions if question.strip()
        ]
        response = QueryResponse(
            status="insufficient_evidence",
            answer=INSUFFICIENT_ANSWER,
            follow_up_questions=questions or list(DEFAULT_FOLLOW_UP_QUESTIONS),
            retrieval_attempts=(await ctx.store.get_state()).retrieval_attempts,
        )
        return IncidentStopEvent(response=response)
