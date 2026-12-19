import re
from collections import Counter
from math import ceil
from statistics import fmean

from devops_rag.config.evaluation import EVALUATION_TOP_K
from devops_rag.models.evaluation import (
    CitationValidity,
    EvaluationCaseResult,
    EvaluationHit,
    EvaluationMetrics,
)
from devops_rag.models.queries import Citation
from devops_rag.models.retrieval import RetrievedChunk
from devops_rag.services.query_service import QueryRun


def recall_at_five(expected: list[str], hits: list[EvaluationHit]) -> float | None:
    if not expected:
        return None
    relevant = set(expected)
    retrieved = {hit.document_id for hit in hits[:EVALUATION_TOP_K]}
    return len(relevant & retrieved) / len(relevant)


def _matches(citation: Citation, chunk: RetrievedChunk) -> bool:
    metadata = chunk.metadata
    return (
        citation.document_id == metadata.document_id
        and citation.title == metadata.title
        and citation.source_url == metadata.source_url
        and citation.excerpt == chunk.text
        and citation.score == chunk.score
        and citation.rerank_score == chunk.rerank_score
    )


def citation_validity(run: QueryRun) -> CitationValidity:
    citations = run.response.citations
    evidence = {chunk.metadata.chunk_id: chunk for chunk in run.answer_evidence}
    markers = {int(value) for value in re.findall(r"\[(\d+)\]", run.response.answer)}
    ids = Counter(citation.id for citation in citations)
    valid = sum(
        1
        for citation in citations
        if ids[citation.id] == 1
        and citation.id in markers
        and citation.chunk_id in evidence
        and _matches(citation, evidence[citation.chunk_id])
    )
    return CitationValidity(
        valid=valid, total=len(citations) + len(markers - ids.keys())
    )


def _mean(values: list[float]) -> float | None:
    return fmean(values) if values else None


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _latency_p95(values: list[float]) -> float | None:
    if not values:
        return None
    return sorted(values)[ceil(0.95 * len(values)) - 1]


def _recall_summary(
    results: list[EvaluationCaseResult],
) -> tuple[int, float | None, float | None]:
    dense = [r.dense_recall_at_5 for r in results if r.dense_recall_at_5 is not None]
    improved = [
        r.improved_recall_at_5 for r in results if r.improved_recall_at_5 is not None
    ]
    return len(dense), _mean(dense), _mean(improved)


def _citation_summary(results: list[EvaluationCaseResult]) -> tuple[int, float | None]:
    checked = sum(result.citation_validity.total for result in results)
    valid = sum(result.citation_validity.valid for result in results)
    return checked, _ratio(valid, checked)


def _groundedness_summary(
    results: list[EvaluationCaseResult],
) -> tuple[int, float | None]:
    grounded = [
        result.groundedness.grounded
        for result in results
        if result.groundedness is not None
    ]
    return len(grounded), _ratio(sum(grounded), len(grounded))


def summarize_results(results: list[EvaluationCaseResult]) -> EvaluationMetrics:
    count, dense, improved = _recall_summary(results)
    checked, validity = _citation_summary(results)
    judged, groundedness = _groundedness_summary(results)
    elapsed = [result.latency_seconds for result in results]
    matched = sum(
        result.response.status == result.expected_status for result in results
    )
    return EvaluationMetrics(
        answerable_cases_evaluated=count,
        dense_recall_at_5=dense,
        improved_recall_at_5=improved,
        citation_reference_validity=validity,
        citations_checked=checked,
        groundedness_rate=groundedness,
        grounded_answers_checked=judged,
        status_accuracy=_ratio(matched, len(results)),
        mean_latency_seconds=_mean(elapsed),
        p95_latency_seconds=_latency_p95(elapsed),
    )
