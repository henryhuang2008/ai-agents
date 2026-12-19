from devops_rag.models.queries import QueryRequest
from devops_rag.services.workflows.incident_workflow import (
    _can_rewrite,
    _distinct_search,
    _version_policy,
)


def test_context_version_can_be_relaxed_but_explicit_version_is_locked() -> None:
    inferred = QueryRequest(
        question="Why is my pod pending?",
        incident_context="Cluster runs Kubernetes 1.35.",
    )
    assert _version_policy(inferred) == ("1.35", False)
    explicit = QueryRequest(
        question="Why is my pod pending?", kubernetes_version="1.35"
    )
    assert _version_policy(explicit) == ("1.35", True)


def test_refinement_budget_allows_only_two_rewrites_by_default() -> None:
    assert _can_rewrite(1, 2)
    assert _can_rewrite(2, 2)
    assert not _can_rewrite(3, 2)
    assert not _can_rewrite(1, 0)


def test_duplicate_rewrite_is_rejected() -> None:
    assert _distinct_search("  POD Pending  ", ["pod pending"]) is None
    assert _distinct_search("FailedScheduling pod pending", ["pod pending"]) is not None
