from hitl.features.approvals.service import ApprovalService
from hitl.features.support.langgraph.workflow import SimulatedDelivery, SupportWorkflow
from hitl.shared.persistence.database import Database
from hitl.shared.recovery import RecoveryService


class FakeAgent:
    def propose_lookup(self, request: str) -> dict:
        return {
            "tool": "lookup_order",
            "arguments": {"order_id": "ORDER-123"},
            "tool_call_id": "acceptance-call",
        }

    def draft_reply(self, request: str, order: dict) -> str:
        return f"Order {order['order_id']} is {order['status']}."


def test_framework_restarts_at_second_checkpoint_and_delivers_once(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'acceptance.sqlite3'}"
    first_service = ApprovalService(Database(database_url))
    first_workflow = SupportWorkflow(
        first_service,
        database_url,
        FakeAgent(),
        SimulatedDelivery(first_service),
    )
    first = first_workflow.start("Check order ORDER-123.", "ORDER-123")
    tool = first_service.list_approvals("pending")[0]
    first_service.decide(tool["id"], "approved", "reviewer")
    second = first_workflow.resume(first["workflow"]["id"])
    response = second["interrupts"][0]

    restarted_service = ApprovalService(Database(database_url))
    restarted = SupportWorkflow(
        restarted_service,
        database_url,
        FakeAgent(),
        SimulatedDelivery(restarted_service),
    )
    restarted_service.decide(response["approval_id"], "approved", "reviewer")
    result = restarted.resume(first["workflow"]["id"])
    assert result["workflow"]["status"] == "completed"
    assert len(restarted_service.list_continuations("completed")) == 2
    with restarted_service.database.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM simulated_deliveries").fetchone()[0] == 1


def test_recovery_snapshot_finds_pending_reviews_and_approved_work(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'recovery.sqlite3'}"
    service = ApprovalService(Database(database_url))
    workflow = service.create_workflow({"order_id": "ORDER-123"}, "support")
    approval = service.create_approval(
        workflow["id"],
        "tool_lookup",
        "v1",
        "support_action",
        {"tool": "lookup_order", "arguments": {"order_id": "ORDER-123"}},
    )
    snapshot = RecoveryService(service).snapshot()
    assert snapshot["pending_approvals"][0]["id"] == approval["id"]
    service.decide(approval["id"], "approved", "reviewer")
    snapshot = RecoveryService(ApprovalService(Database(database_url))).snapshot()
    assert len(snapshot["pending_continuations"]) == 1


def test_repeated_continuation_claim_does_not_increment_attempts(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'claim.sqlite3'}"
    service = ApprovalService(Database(database_url))
    workflow = service.create_workflow({"order_id": "ORDER-123"}, "support")
    approval = service.create_approval(
        workflow["id"],
        "tool_lookup",
        "v1",
        "support_action",
        {"tool": "lookup_order", "arguments": {"order_id": "ORDER-123"}},
    )
    service.decide(approval["id"], "approved", "reviewer")
    first = service.claim_continuation(
        approval["id"],
        "v1",
        {"tool": "lookup_order", "arguments": {"order_id": "ORDER-123"}},
    )
    second = service.claim_continuation(
        approval["id"],
        "v1",
        {"tool": "lookup_order", "arguments": {"order_id": "ORDER-123"}},
    )
    assert first["id"] == second["id"]
    assert second["attempt_count"] == 1
