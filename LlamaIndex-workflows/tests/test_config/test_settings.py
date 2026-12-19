import pytest
from pydantic import ValidationError

from devops_rag.config import Settings


def test_config_accepts_valid_limits() -> None:
    settings = Settings(provider_timeout_seconds=20, max_query_rewrites=1)
    assert settings.provider_timeout_seconds == 20
    assert settings.max_query_rewrites == 1


def test_config_rejects_invalid_timeout() -> None:
    with pytest.raises(ValidationError):
        Settings(provider_timeout_seconds=0)


def test_config_rejects_negative_retry_limit() -> None:
    with pytest.raises(ValidationError):
        Settings(max_query_rewrites=-1)


def test_config_rejects_overlap_at_chunk_size() -> None:
    with pytest.raises(ValidationError, match="Chunk overlap"):
        Settings(chunk_size_tokens=64, chunk_overlap_tokens=64)


def test_config_rejects_invalid_retrieval_count() -> None:
    with pytest.raises(ValidationError):
        Settings(retrieval_top_k=0)


def test_active_collection_preserves_dense_collection_setting() -> None:
    settings = Settings(
        qdrant_collection="dense-test",
        qdrant_hybrid_collection="hybrid-test",
        retrieval_mode="hybrid",
    )
    assert settings.active_collection == "hybrid-test"
    assert (
        settings.model_copy(update={"retrieval_mode": "dense"}).active_collection
        == "dense-test"
    )


def test_candidate_count_covers_final_count() -> None:
    with pytest.raises(ValidationError, match="candidate count"):
        Settings(retrieval_candidate_k=3, retrieval_top_k=5)
