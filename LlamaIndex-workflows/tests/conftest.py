from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from qdrant_client import AsyncQdrantClient

from devops_rag.config import Settings
from devops_rag.config.evaluation import DEFAULT_BAILIAN_TEST_BUDGET
from devops_rag.dependencies import create_qdrant_client
from devops_rag.lib.providers import BailianRequestBudget, use_bailian_request_budget
from devops_rag.models.documents import SourceManifest
from devops_rag.repositories.source_repository import SourceRepository
from devops_rag.repositories.vector_repository import VectorRepository

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PROJECT_MANIFEST = FIXTURES.parent.parent / "data" / "sources.json"

type IsolatedIndex = tuple[Settings, AsyncQdrantClient, VectorRepository]


@pytest.fixture(scope="session", autouse=True)
def limit_bailian_test_requests() -> Iterator[None]:
    with use_bailian_request_budget(BailianRequestBudget(DEFAULT_BAILIAN_TEST_BUDGET)):
        yield


@pytest.fixture
def real_source_manifest(tmp_path: Path) -> Path:
    source = SourceRepository().load_manifest(PROJECT_MANIFEST).sources[0]
    source = source.model_copy(update={"path": Path("source.md")})
    (tmp_path / "source.md").write_text(
        (FIXTURES / "memory-limits.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    path = tmp_path / "sources.json"
    path.write_text(
        SourceManifest(sources=[source]).model_dump_json(), encoding="utf-8"
    )
    return path


@pytest.fixture
async def isolated_index() -> AsyncIterator[IsolatedIndex]:
    collection = f"devops_rag_test_{uuid4().hex}"
    settings = Settings(
        qdrant_collection=collection, qdrant_hybrid_collection=collection
    )
    client = create_qdrant_client(settings)
    try:
        yield settings, client, VectorRepository(client, settings.qdrant_collection)
    finally:
        if await client.collection_exists(settings.qdrant_collection):
            await client.delete_collection(settings.qdrant_collection)
        await client.close()
