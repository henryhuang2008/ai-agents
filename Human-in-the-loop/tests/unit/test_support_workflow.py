from hitl.features.approvals.service import ApprovalService
from hitl.features.support.langgraph.workflow import SimulatedDelivery, SupportWorkflow
from hitl.shared.persistence.database import Database


class FakeAgent:
    def propose_lookup(self, request: str) -> dict:
        return {
            "tool": "lookup_order",
            "arguments": {"order_id": "ORDER-123"},
            "tool_call_id": "fake-tool-call",
        }

    def draft_reply(self, request: str, order: dict) -> str:
        return f"Your order {order['order_id']} is {order['status']}."


def build_workflow(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'app.sqlite3'}"
    service = ApprovalService(Database(database_url))
    delivery = SimulatedDelivery()
    workflow = SupportWorkflow(service, database_url, FakeAgent(), delivery)
    return service, workflow, delivery


def test_workflow_pauses_twice_and_delivers_only_after_both_approvals(tmp_path) -> None:
    service, workflow, delivery = build_workflow(tmp_path)
    first = workflow.start("Check order ORDER-123 and draft a reply.", "ORDER-123")
    assert first["waiting"] is True
    assert first["interrupts"][0]["checkpoint"] == "tool_lookup"
    assert delivery.deliveries == []

    tool_approval = service.list_approvals("pending")[0]
    service.decide(tool_approval["id"], "approved", "reviewer")
    second = workflow.resume(first["workflow"]["id"])
    assert second["waiting"] is True
    assert second["interrupts"][0]["checkpoint"] == "response_review"
    assert delivery.deliveries == []

    response_approval = service.list_approvals("pending")[0]
    service.decide(response_approval["id"], "approved", "reviewer")
    final = workflow.resume(first["workflow"]["id"])
    assert final["waiting"] is False
    assert final["workflow"]["status"] == "completed"
    assert len(delivery.deliveries) == 1


def test_rejecting_tool_stops_before_lookup_and_delivery(tmp_path) -> None:
    service, workflow, delivery = build_workflow(tmp_path)
    first = workflow.start("Check order ORDER-123 and draft a reply.", "ORDER-123")
    approval = service.list_approvals("pending")[0]
    service.decide(approval["id"], "rejected", "reviewer")
    final = workflow.resume(first["workflow"]["id"])
    assert final["workflow"]["status"] == "rejected"
    assert delivery.deliveries == []
    assert len(service.list_approvals("pending")) == 0


def test_rejecting_response_stops_before_delivery(tmp_path) -> None:
    service, workflow, delivery = build_workflow(tmp_path)
    first = workflow.start("Check order ORDER-123 and draft a reply.", "ORDER-123")
    tool_approval = service.list_approvals("pending")[0]
    service.decide(tool_approval["id"], "approved", "reviewer")
    second = workflow.resume(first["workflow"]["id"])
    response_approval = service.list_approvals("pending")[0]
    service.decide(response_approval["id"], "rejected", "reviewer")
    final = workflow.resume(second["workflow"]["id"])
    assert final["workflow"]["status"] == "rejected"
    assert delivery.deliveries == []

