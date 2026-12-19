from __future__ import annotations

import json
from datetime import UTC, datetime
from time import perf_counter
from typing import TYPE_CHECKING

from devops_rag.config import Settings
from devops_rag.config.evaluation import (
    CITATION_VALIDITY_TARGET,
    EVALUATION_TOP_K,
    GROUNDEDNESS_PROMPT,
    RECALL_TARGET,
)
from devops_rag.lib.providers import (
    BailianRequestBudget,
    BailianRequestBudgetExceeded,
    ProviderError,
    ProviderOutputError,
)
from devops_rag.lib.structured_chat import invoke_structured
from devops_rag.models.evaluation import (
    EvaluationCase,
    EvaluationCaseResult,
    EvaluationConfiguration,
    EvaluationDataset,
    EvaluationHit,
    EvaluationMetrics,
    EvaluationReport,
    EvaluationTargets,
    GroundednessAssessment,
)
from devops_rag.models.retrieval import RetrievedChunk
from devops_rag.repositories.vector_repository import (
    VectorRepository,
    VectorStorageError,
)
from devops_rag.services.evaluation_metrics import (
    citation_validity,
    recall_at_five,
    summarize_results,
)
from devops_rag.services.query_service import (
    QueryExecutionError,
    QueryRun,
    QueryService,
)

if TYPE_CHECKING:
    from langchain_community.document_compressors.dashscope_rerank import (
        DashScopeRerank,
    )
    from langchain_deepseek import ChatDeepSeek
    from llama_index.core.base.embeddings.base import BaseEmbedding


def _configuration(settings: Settings) -> EvaluationConfiguration:
    return EvaluationConfiguration(
        dense_collection=settings.qdrant_collection,
        improved_collection=settings.active_collection,
        embedding_model=settings.bailian_embedding_model,
        rerank_model=settings.bailian_rerank_model if settings.rerank_enabled else None,
        candidate_k=settings.retrieval_candidate_k,
        top_k=EVALUATION_TOP_K,
    )


def _target_met(value: float | None, target: float, complete: bool) -> bool | None:
    return value >= target if complete and value is not None else None


def _targets(metrics: EvaluationMetrics, complete: bool) -> EvaluationTargets:
    return EvaluationTargets(
        recall=RECALL_TARGET,
        citation_reference_validity=CITATION_VALIDITY_TARGET,
        recall_met=_target_met(metrics.improved_recall_at_5, RECALL_TARGET, complete),
        citation_validity_met=_target_met(
            metrics.citation_reference_validity, CITATION_VALIDITY_TARGET, complete
        ),
    )


def build_report(
    settings: Settings,
    dataset: EvaluationDataset,
    results: list[EvaluationCaseResult],
    *,
    blocked_case_id: str | None = None,
    error: str | None = None,
    budget: BailianRequestBudget | None = None,
    limited: bool = False,
) -> EvaluationReport:
    metrics = summarize_results(results)
    complete = not limited and error is None and len(results) == len(dataset.questions)
    return EvaluationReport(
        status="completed" if complete else "limited" if limited else "blocked",
        recorded_at=datetime.now(UTC),
        dataset_count=len(dataset.questions),
        cases_completed=len(results),
        configuration=_configuration(settings),
        targets=_targets(metrics, complete),
        bailian_request_budget=budget.limit if budget else None,
        bailian_requests_used=budget.used if budget else 0,
        blocked_case_id=blocked_case_id,
        error=error,
        metrics=metrics,
        results=results,
    )


def _hits(chunks: list[RetrievedChunk]) -> list[EvaluationHit]:
    return [
        EvaluationHit(
            document_id=chunk.metadata.document_id,
            chunk_id=chunk.metadata.chunk_id,
            score=chunk.score,
            rerank_score=chunk.rerank_score,
        )
        for chunk in chunks[:EVALUATION_TOP_K]
    ]


def _groundedness_input(case: EvaluationCase, run: QueryRun) -> str:
    return json.dumps(
        {
            "question": case.request.model_dump(mode="json"),
            "answer": run.response.answer,
            "citations": [
                citation.model_dump(mode="json") for citation in run.response.citations
            ],
        },
        ensure_ascii=False,
    )


class EvaluationService:
    def __init__(
        self,
        settings: Settings,
        dense: VectorRepository,
        improved: VectorRepository,
        embeddings: BaseEmbedding,
        chat: ChatDeepSeek,
        reranker: DashScopeRerank | None = None,
        budget: BailianRequestBudget | None = None,
    ) -> None:
        self._settings = settings
        self._dense = dense
        self._chat = chat
        self._budget = budget
        self._queries = QueryService(settings, improved, embeddings, chat, reranker)

    async def run(self, dataset: EvaluationDataset) -> EvaluationReport:
        results: list[EvaluationCaseResult] = []
        for case in dataset.questions:
            try:
                result = await self._evaluate_case(case)
            except (ProviderError, VectorStorageError, QueryExecutionError) as error:
                return build_report(
                    self._settings,
                    dataset,
                    results,
                    blocked_case_id=case.id,
                    error=str(error),
                    budget=self._budget,
                    limited=isinstance(error, BailianRequestBudgetExceeded),
                )
            results.append(result)
        return build_report(self._settings, dataset, results, budget=self._budget)

    async def _evaluate_case(self, case: EvaluationCase) -> EvaluationCaseResult:
        run, elapsed = await self._timed_query(case)
        dense, improved = await self._retrieve_case(run)
        groundedness, groundedness_error = await self._judge(case, run)
        return EvaluationCaseResult(
            case_id=case.id,
            question=case.request.question,
            expected_status=case.expected_status,
            expected_document_ids=case.expected_document_ids,
            dense_hits=dense,
            improved_hits=improved,
            dense_recall_at_5=recall_at_five(case.expected_document_ids, dense),
            improved_recall_at_5=recall_at_five(case.expected_document_ids, improved),
            response=run.response,
            citation_validity=citation_validity(run),
            groundedness=groundedness,
            groundedness_error=groundedness_error,
            latency_seconds=elapsed,
        )

    async def _timed_query(self, case: EvaluationCase) -> tuple[QueryRun, float]:
        started = perf_counter()
        run = await self._queries.query_with_trace(case.request)
        return run, perf_counter() - started

    async def _retrieve_case(
        self, run: QueryRun
    ) -> tuple[list[EvaluationHit], list[EvaluationHit]]:
        if not run.initial_query_vector:
            raise QueryExecutionError(
                "Evaluation requires the actual initial query embedding."
            )
        dense = await self._dense.search(
            run.initial_query_vector,
            EVALUATION_TOP_K,
            embedding_model=self._settings.bailian_embedding_model,
            kubernetes_version=run.initial_version,
        )
        return _hits(dense), _hits(run.initial_ranked_chunks)

    async def _judge(
        self, case: EvaluationCase, run: QueryRun
    ) -> tuple[GroundednessAssessment | None, str | None]:
        if run.response.status != "answered":
            return None, None
        try:
            assessment = await invoke_structured(
                self._chat,
                GroundednessAssessment,
                GROUNDEDNESS_PROMPT,
                _groundedness_input(case, run),
            )
        except ProviderOutputError as error:
            return None, str(error)
        return assessment, None
