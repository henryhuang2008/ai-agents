import json
from pathlib import Path

import pytest
from pydantic import HttpUrl
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as qdrant

from devops_rag.config import Settings
from devops_rag.dependencies import create_embeddings, create_qdrant_client
from devops_rag.lib.vector_store import SPARSE_VECTOR_NAME
from devops_rag.models.documents import SourceManifest
from devops_rag.repositories.source_repository import SourceError, SourceRepository
from devops_rag.repositories.vector_repository import (
    DENSE_VECTOR_NAME,
    VectorRepository,
)
from devops_rag.services.ingestion_service import IngestionService

type IsolatedIndex = tuple[Settings, AsyncQdrantClient, VectorRepository]
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _service(settings: Settings, repository: VectorRepository) -> IngestionService:
    return IngestionService(
        settings, SourceRepository(), repository, create_embeddings(settings)
    )


async def _points(client: AsyncQdrantClient, collection: str) -> list[qdrant.Record]:
    points, offset = await client.scroll(collection, limit=100, with_vectors=True)
    assert offset is None
    return points


def _verify_point(point: qdrant.Record, dimensions: int) -> None:
    payload = point.payload
    assert payload is not None
    assert payload["document_id"] == "k8s-resource-management"
    assert payload["chunk_id"] == str(point.id)
    assert payload["kubernetes_version"] == "1.35"
    assert "oomkilled" in payload["categories"]
    assert payload["source_url"].startswith("https://v1-35.docs.kubernetes.io/")
    assert payload["indexed_at"]
    assert payload["content_hash"]
    assert "out of memory (OOM) kills" in json.loads(payload["_node_content"])["text"]
    assert isinstance(point.vector, dict)
    vector = point.vector[DENSE_VECTOR_NAME]
    assert isinstance(vector, list) and len(vector) == dimensions
    sparse = point.vector[SPARSE_VECTOR_NAME]
    assert isinstance(sparse, qdrant.SparseVector) and sparse.indices and sparse.values


def _replace_source(manifest: Path) -> None:
    (manifest.parent / "source.md").write_text(
        (FIXTURES / "resource-scheduling.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )


@pytest.mark.live
async def test_ingestion_repeat_and_refresh(
    real_source_manifest: Path,
    isolated_index: IsolatedIndex,
) -> None:
    settings, client, repository = isolated_index
    service = _service(settings, repository)
    first = await service.ingest(real_source_manifest)
    assert first.indexed == 1 and first.failed == 0
    before = await _points(client, settings.qdrant_collection)
    assert len(before) == first.chunks == 1
    _verify_point(before[0], settings.embedding_dimensions)
    repeated = await service.ingest(real_source_manifest)
    assert repeated.skipped == 1 and repeated.chunks == first.chunks
    assert await _points(client, settings.qdrant_collection) == before
    _replace_source(real_source_manifest)
    refreshed = await service.ingest(real_source_manifest)
    assert refreshed.indexed == 1 and refreshed.failed == 0
    after = await _points(client, settings.qdrant_collection)
    assert len(after) == refreshed.chunks == 1
    assert before[0].id != after[0].id
    assert after[0].payload and before[0].payload
    assert after[0].payload["content_hash"] != before[0].payload["content_hash"]


@pytest.mark.live
async def test_ingestion_recovers_missing_point(
    real_source_manifest: Path,
    isolated_index: IsolatedIndex,
) -> None:
    settings, _, repository = isolated_index
    settings = settings.model_copy(
        update={"chunk_size_tokens": 64, "chunk_overlap_tokens": 8}
    )
    service = _service(settings, repository)
    first = await service.ingest(real_source_manifest)
    assert first.indexed == 1 and first.chunks > 1
    expected = await repository.document_point_ids("k8s-resource-management")
    await repository.delete_points({next(iter(expected))})
    recovered = await service.ingest(real_source_manifest)
    assert recovered.indexed == 1 and recovered.chunks == first.chunks
    assert await repository.document_point_ids("k8s-resource-management") == expected


@pytest.mark.live
async def test_wrong_embedding_dimensions_reports_failure(
    real_source_manifest: Path,
    isolated_index: IsolatedIndex,
) -> None:
    settings, client, repository = isolated_index
    settings = settings.model_copy(
        update={"embedding_dimensions": settings.embedding_dimensions + 1}
    )
    report = await _service(settings, repository).ingest(real_source_manifest)
    assert report.failed == 1
    assert report.results[0].error and "embedding dimensions" in report.results[0].error
    assert (await client.count(settings.qdrant_collection, exact=True)).count == 0


@pytest.mark.live
async def test_empty_manifest_does_not_create_collection(
    real_source_manifest: Path,
    isolated_index: IsolatedIndex,
) -> None:
    settings, client, repository = isolated_index
    real_source_manifest.write_text('{"sources": []}', encoding="utf-8")
    report = await _service(settings, repository).ingest(real_source_manifest)
    assert report.results == []
    assert not await client.collection_exists(settings.qdrant_collection)


@pytest.mark.live
async def test_ingestion_continues_after_unreadable_source(
    real_source_manifest: Path,
    isolated_index: IsolatedIndex,
) -> None:
    settings, client, repository = isolated_index
    source = SourceRepository().load_manifest(real_source_manifest).sources[0]
    missing = source.model_copy(
        update={"document_id": "unreadable-source", "path": Path("missing.md")}
    )
    manifest = SourceManifest(sources=[missing, source])
    real_source_manifest.write_text(manifest.model_dump_json(), encoding="utf-8")
    report = await _service(settings, repository).ingest(real_source_manifest)
    assert report.failed == 1 and report.indexed == 1
    assert report.results[0].error and "Cannot read" in report.results[0].error
    assert (await client.count(settings.qdrant_collection, exact=True)).count == 1


async def test_unavailable_qdrant_reports_failure(real_source_manifest: Path) -> None:
    settings = Settings(
        qdrant_url=HttpUrl("http://127.0.0.1:1"), qdrant_timeout_seconds=1
    )
    client = create_qdrant_client(settings)
    try:
        repository = VectorRepository(client, settings.qdrant_collection)
        report = await _service(settings, repository).ingest(real_source_manifest)
        assert report.failed == 1 and report.indexed == 0
        assert (
            report.results[0].error and "Cannot reach Qdrant" in report.results[0].error
        )
    finally:
        await client.close()


async def test_workflow_preserves_manifest_errors(tmp_path: Path) -> None:
    settings = Settings()
    client = create_qdrant_client(settings)
    path = tmp_path / "missing.json"
    try:
        repository = VectorRepository(client, settings.active_collection)
        with pytest.raises(SourceError, match="Cannot read"):
            await _service(settings, repository).ingest(path)
    finally:
        await client.close()
