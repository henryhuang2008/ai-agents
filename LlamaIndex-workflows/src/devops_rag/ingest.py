import argparse
import asyncio
from pathlib import Path

from pydantic import ValidationError

from devops_rag.config import Settings
from devops_rag.lib.providers import (
    MissingProviderKeyError,
    ProviderError,
    create_chat_model,
    create_embeddings,
    create_qdrant_client,
)
from devops_rag.models.documents import IngestionReport
from devops_rag.models.queries import QueryRequest, QueryResponse
from devops_rag.repositories.source_repository import SourceError, SourceRepository
from devops_rag.repositories.vector_repository import (
    VectorRepository,
    VectorStorageError,
)
from devops_rag.services.ingestion_lock import (
    IngestionLockError,
    collection_ingestion_lock,
)
from devops_rag.services.ingestion_service import (
    IngestionExecutionError,
    IngestionService,
)
from devops_rag.services.provider_service import ProviderService
from devops_rag.services.query_service import QueryExecutionError, QueryService


async def _check_providers() -> None:
    settings = Settings()
    service = ProviderService(settings.provider_timeout_seconds)
    await service.check_chat(create_chat_model(settings))
    print(f"DeepSeek ({settings.deepseek_model}): ready")
    dimensions = await service.check_embeddings(create_embeddings(settings))
    print(f"Bailian ({settings.bailian_embedding_model}): {dimensions} dimensions")


async def _ingest(path: Path) -> IngestionReport:
    settings = Settings()
    embeddings = create_embeddings(settings)
    with collection_ingestion_lock(
        str(settings.qdrant_url), settings.active_collection
    ):
        client = create_qdrant_client(settings)
        service = IngestionService(
            settings,
            SourceRepository(),
            VectorRepository(client, settings.active_collection),
            embeddings,
        )
        try:
            return await service.ingest(path)
        finally:
            await client.close()


def _print_report(report: IngestionReport) -> None:
    for result in report.results:
        detail = f": {result.error}" if result.error else f" ({result.chunks} chunks)"
        print(f"{result.status.upper()} {result.document_id}{detail}")
    print(
        f"Indexed: {report.indexed}; skipped: {report.skipped}; "
        f"failed: {report.failed}; chunks: {report.chunks}"
    )


async def _query(request: QueryRequest) -> QueryResponse:
    settings = Settings()
    embeddings = create_embeddings(settings)
    chat = create_chat_model(settings)
    client = create_qdrant_client(settings)
    service = QueryService(
        settings,
        VectorRepository(client, settings.active_collection),
        embeddings,
        chat,
    )
    try:
        return await service.query(request)
    finally:
        await client.close()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="DevOps RAG knowledge base tools")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "check-providers", help="Verify live DeepSeek and Bailian access"
    )
    ingest = commands.add_parser("ingest", help="Index sources from a local manifest")
    ingest.add_argument("--manifest", type=Path, required=True)
    query = commands.add_parser("query", help="Investigate a Kubernetes incident")
    query.add_argument("--question", required=True)
    query.add_argument("--kubernetes-version")
    query.add_argument("--incident-context")
    return parser


async def _execute(args: argparse.Namespace) -> int:
    if args.command == "check-providers":
        await _check_providers()
        return 0
    if args.command == "query":
        request = QueryRequest(
            question=args.question,
            kubernetes_version=args.kubernetes_version,
            incident_context=args.incident_context,
        )
        response = await _query(request)
        print(response.model_dump_json(indent=2))
        return 0
    report = await _ingest(args.manifest)
    _print_report(report)
    return int(report.failed > 0)


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    try:
        exit_code = asyncio.run(_execute(args))
    except (
        SourceError,
        MissingProviderKeyError,
        IngestionLockError,
        IngestionExecutionError,
        ProviderError,
        QueryExecutionError,
        VectorStorageError,
        ValidationError,
    ) as error:
        parser.exit(1, f"{error}\n")
    if exit_code:
        raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
