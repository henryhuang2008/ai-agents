from uuid import uuid4

import pytest

from devops_rag.services.ingestion_lock import (
    IngestionLockError,
    collection_ingestion_lock,
)


def test_lock_rejects_concurrent_local_writer() -> None:
    collection = f"test_{uuid4().hex}"
    url = "http://localhost:6333"
    with collection_ingestion_lock(url, collection):
        with (
            pytest.raises(IngestionLockError, match="already running"),
            collection_ingestion_lock(url, collection),
        ):
            pytest.fail("Concurrent ingestion acquired the same lock.")
    with collection_ingestion_lock(url, collection):
        pass
