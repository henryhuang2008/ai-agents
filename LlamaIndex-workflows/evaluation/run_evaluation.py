import argparse
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from pydantic import ValidationError

from devops_rag.config import Settings
from devops_rag.config.evaluation import DEFAULT_BAILIAN_TEST_BUDGET, EVALUATION_TOP_K
from devops_rag.lib.providers import (
    BailianRequestBudget,
    MissingProviderKeyError,
    close_chat_model,
    create_chat_model,
    create_embeddings,
    create_qdrant_client,
)
from devops_rag.lib.reranking import create_reranker
from devops_rag.models.evaluation import EvaluationDataset, EvaluationReport
from devops_rag.repositories.evaluation_repository import load_evaluation_dataset
from devops_rag.repositories.source_repository import SourceError
from devops_rag.repositories.vector_repository import VectorRepository
from devops_rag.services.evaluation_service import EvaluationService, build_report


def _benchmark_settings() -> Settings:
    configured = Settings()
    return configured.model_copy(
        update={
            "retrieval_mode": "hybrid",
            "rerank_enabled": True,
            "retrieval_top_k": EVALUATION_TOP_K,
            "retrieval_candidate_k": max(
                EVALUATION_TOP_K, configured.retrieval_candidate_k
            ),
        }
    )


@asynccontextmanager
async def _evaluation_lifespan(
    settings: Settings, budget: BailianRequestBudget
) -> AsyncIterator[EvaluationService]:
    embeddings = create_embeddings(settings, budget)
    reranker = create_reranker(settings, budget)
    chat = create_chat_model(settings)
    client = create_qdrant_client(settings)
    try:
        dense = VectorRepository(client, settings.qdrant_collection)
        improved = VectorRepository(client, settings.active_collection)
        yield EvaluationService(
            settings, dense, improved, embeddings, chat, reranker, budget
        )
    finally:
        try:
            await client.close()
        finally:
            await close_chat_model(chat)


async def run_evaluation(
    dataset: EvaluationDataset,
    settings: Settings,
    budget: BailianRequestBudget,
) -> EvaluationReport:
    try:
        async with _evaluation_lifespan(settings, budget) as service:
            return await service.run(dataset)
    except MissingProviderKeyError as error:
        return build_report(
            settings,
            dataset,
            [],
            blocked_case_id="startup",
            error=str(error),
            budget=budget,
        )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Evaluate the real DevOps RAG corpus and workflow"
    )
    parser.add_argument(
        "--dataset", type=Path, default=Path("evaluation/incident_questions.json")
    )
    parser.add_argument("--manifest", type=Path, default=Path("data/sources.json"))
    parser.add_argument(
        "--output", type=Path, default=Path("evaluation/mvp_results.json")
    )
    parser.add_argument(
        "--max-bailian-requests", type=int, default=DEFAULT_BAILIAN_TEST_BUDGET
    )
    return parser


def _write_report(path: Path, report: EvaluationReport) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(
        f"Evaluation {report.status}: "
        f"{report.cases_completed}/{report.dataset_count} cases"
    )
    print(
        f"Bailian requests: {report.bailian_requests_used}/"
        f"{report.bailian_request_budget}"
    )
    print(f"Results: {path}")
    if report.error:
        print(report.error)
        raise SystemExit(1)
    print(report.metrics.model_dump_json(indent=2))


def main() -> None:
    parser = _parser()
    args = parser.parse_args()
    try:
        dataset = load_evaluation_dataset(args.dataset, args.manifest)
        settings = _benchmark_settings()
        budget = BailianRequestBudget(args.max_bailian_requests)
    except (OSError, UnicodeError, ValidationError, SourceError, ValueError) as error:
        parser.exit(2, f"Cannot start evaluation: {error}\n")
    report = asyncio.run(run_evaluation(dataset, settings, budget))
    _write_report(args.output, report)


if __name__ == "__main__":
    main()
