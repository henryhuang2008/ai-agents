import json
from pathlib import Path

import pytest
from llama_index.core.vector_stores.utils import metadata_dict_to_node

from devops_rag.config import Settings
from devops_rag.lib.providers import BailianRequestBudget, create_qdrant_client
from devops_rag.models.evaluation import EvaluationDataset, EvaluationHit
from devops_rag.models.queries import DraftAnswer, GroundedStatement
from devops_rag.models.retrieval import RetrievedChunk, StoredChunkMetadata
from devops_rag.services.evaluation_metrics import (
    citation_validity,
    recall_at_five,
    summarize_results,
)
from devops_rag.services.evaluation_service import build_report
from devops_rag.services.query_service import QueryRun
from devops_rag.services.workflows.answer_validation import validate_answer

ROOT = Path(__file__).resolve().parents[2]


def _dataset() -> EvaluationDataset:
    return EvaluationDataset.model_validate_json(
        (ROOT / "evaluation/incident_questions.json").read_text(encoding="utf-8")
    )


def test_recall_uses_recorded_real_dense_results() -> None:
    baseline = json.loads(
        (ROOT / "evaluation/dense_baseline.json").read_text(encoding="utf-8")
    )
    oom = baseline["questions"][0]
    hits = [EvaluationHit.model_validate(hit) for hit in oom["retrieved"]]
    assert recall_at_five(oom["expected_document_ids"], hits) == 1.0
    assert recall_at_five([], hits) is None


def test_empty_evaluation_has_no_fabricated_metrics() -> None:
    metrics = summarize_results([])
    assert metrics.dense_recall_at_5 is None
    assert metrics.improved_recall_at_5 is None
    assert metrics.citation_reference_validity is None
    assert metrics.groundedness_rate is None
    assert metrics.mean_latency_seconds is None


def test_blocked_evaluation_retains_pending_targets() -> None:
    dataset = _dataset()
    report = build_report(
        Settings(), dataset, [], blocked_case_id="oom-01", error="Provider unavailable"
    )
    assert report.status == "blocked" and report.cases_completed == 0
    assert report.dataset_count == 25
    assert (
        report.targets.recall_met is None
        and report.targets.citation_validity_met is None
    )


def test_limited_evaluation_reports_actual_request_budget() -> None:
    dataset = _dataset()
    budget = BailianRequestBudget(limit=1)
    budget.claim()
    report = build_report(
        Settings(),
        dataset,
        [],
        blocked_case_id="oom-01",
        error="Budget reached",
        budget=budget,
        limited=True,
    )
    assert report.status == "limited" and report.cases_completed == 0
    assert report.bailian_request_budget == report.bailian_requests_used == 1
    assert (
        report.targets.recall_met is None
        and report.targets.citation_validity_met is None
    )


async def _stored_evidence() -> RetrievedChunk:
    comparison = json.loads(
        (ROOT / "evaluation/stage4_comparison.json").read_text(encoding="utf-8")
    )
    hit = comparison["semantic"][0]["reranked"][0]
    client = create_qdrant_client(Settings())
    try:
        records = await client.retrieve(
            comparison["hybrid_collection"], ids=[hit["chunk_id"]], with_payload=True
        )
    finally:
        await client.close()
    payload = records[0].payload
    assert payload is not None
    node = metadata_dict_to_node(payload)
    metadata = StoredChunkMetadata.model_validate(payload)
    return RetrievedChunk(
        metadata, node.get_content(), hit["score"], hit["rerank_score"]
    )


@pytest.mark.live
async def test_citation_metric_checks_actual_stored_evidence() -> None:
    chunk = await _stored_evidence()
    draft = DraftAnswer(
        statements=[
            GroundedStatement(text=chunk.text, citation_ids=[chunk.metadata.chunk_id])
        ]
    )
    response = validate_answer(draft, [chunk])
    assert response is not None
    valid = citation_validity(QueryRun(response=response, answer_evidence=[chunk]))
    assert valid.valid == valid.total == 1
    invalid = response.model_copy(update={"answer": f"{response.answer} [999]"})
    wrong = citation_validity(QueryRun(response=invalid, answer_evidence=[chunk]))
    assert wrong.valid == 1 and wrong.total == 2
