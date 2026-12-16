import pytest

from hitl.features.approvals.service import (
    ApprovalAlreadyDecided,
    ApprovalService,
    ProposalMismatch,
)
from hitl.shared.persistence.database import Database


@pytest.fixture
def service(tmp_path) -> ApprovalService:
    return ApprovalService(Database(f"sqlite:///{tmp_path / 'approvals.sqlite3'}"))


def create_pending(service: ApprovalService) -> tuple[dict, dict]:
    workflow = service.create_workflow({"message": "Check ORDER-123"}, "support")
    approval = service.create_approval(
        workflow["id"],
        "order_lookup",
        "v1",
        "tool_call",
        {"tool": "lookup_order", "order_id": "ORDER-123"},
        {"thread_id": workflow["id"], "interrupt": "tool"},
    )
    return workflow, approval


def test_approval_is_persisted_and_deduplicated(service: ApprovalService) -> None:
    workflow, approval = create_pending(service)
    duplicate = service.create_approval(
        workflow["id"],
        "order_lookup",
        "v1",
        "tool_call",
        {"tool": "lookup_order", "order_id": "ORDER-123"},
    )
    assert duplicate["id"] == approval["id"]
    assert len(service.list_approvals("pending")) == 1
    assert service.get_workflow(workflow["id"])["status"] == "waiting_for_approval"


def test_approve_creates_one_continuation_and_repeated_decision_fails(
    service: ApprovalService,
) -> None:
    workflow, approval = create_pending(service)
    decision = service.decide(approval["id"], "approved", "reviewer")
    assert decision["continuation_id"]
    with pytest.raises(ApprovalAlreadyDecided):
        service.decide(approval["id"], "approved", "reviewer")
    with service.database.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM continuations").fetchone()[0] == 1
    assert service.get_workflow(workflow["id"])["status"] == "running"


def test_rejection_terminates_without_continuation(service: ApprovalService) -> None:
    workflow, approval = create_pending(service)
    service.decide(approval["id"], "rejected", "reviewer", "Not authorized")
    assert service.get_workflow(workflow["id"])["status"] == "rejected"
    with service.database.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM continuations").fetchone()[0] == 0


def test_claim_requires_exact_approved_proposal_and_is_idempotent(service: ApprovalService) -> None:
    workflow, approval = create_pending(service)
    service.decide(approval["id"], "approved", "reviewer")
    with pytest.raises(ProposalMismatch):
        service.claim_continuation(approval["id"], "v2", {"tool": "lookup_order"})
    first = service.claim_continuation(
        approval["id"], "v1", {"tool": "lookup_order", "order_id": "ORDER-123"}
    )
    second = service.claim_continuation(
        approval["id"], "v1", {"tool": "lookup_order", "order_id": "ORDER-123"}
    )
    assert first["id"] == second["id"]
    assert second["attempt_count"] == 1


def test_changed_payload_requires_a_new_proposal_version(service: ApprovalService) -> None:
    workflow, _ = create_pending(service)
    with pytest.raises(ProposalMismatch):
        service.create_approval(
            workflow["id"],
            "order_lookup",
            "v1",
            "tool_call",
            {"tool": "lookup_order", "order_id": "ORDER-999"},
        )

