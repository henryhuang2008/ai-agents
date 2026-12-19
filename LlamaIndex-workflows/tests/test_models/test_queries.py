import pytest
from pydantic import ValidationError

from devops_rag.models.queries import QueryRequest, QueryResponse


def test_query_normalizes_kubernetes_patch_version() -> None:
    request = QueryRequest(
        question="Why is my pod OOMKilled?", kubernetes_version="v1.35.2"
    )
    assert request.kubernetes_version == "1.35"


def test_query_rejects_blank_question() -> None:
    with pytest.raises(ValidationError):
        QueryRequest(question="   ")


def test_answered_response_requires_citations() -> None:
    with pytest.raises(ValidationError, match="requires citations"):
        QueryResponse(status="answered", answer="Inspect pod events.")
