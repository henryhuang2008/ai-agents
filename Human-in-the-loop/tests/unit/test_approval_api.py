from fastapi.testclient import TestClient

from hitl.app.api.main import create_app
from hitl.features.approvals.service import ApprovalService
from hitl.features.support.langgraph.workflow import SimulatedDelivery, SupportWorkflow
from hitl.shared.persistence.database import Database


class FakeSupportAgent:
    def __init__(self) -> None:
        self.proposal_count = 0
        self.draft_count = 0

    def propose_lookup(self, request: str) -> dict:
        self.proposal_count += 1
        return {
            "tool": "lookup_order",
            "arguments": {"order_id": "ORDER-123"},
            "tool_call_id": "fake-tool-call",
        }

    def draft_reply(self, request: str, order: dict) -> str:
        self.draft_count += 1
        return f"Your order {order['order_id']} is {order['status']}."


def test_api_creates_lists_and_decides_approval(tmp_path) -> None:
    service = ApprovalService(Database(f"sqlite:///{tmp_path / 'api.sqlite3'}"))
    client = TestClient(create_app(service))
    workflow = client.post(
        "/workflows",
        json={"request_data": {"message": "Check ORDER-123"}, "execution_type": "support"},
    ).json()
    approval = client.post(
        "/approvals",
        json={
            "workflow_id": workflow["id"],
            "checkpoint": "order_lookup",
            "proposal_version": "v1",
            "action_type": "tool_call",
            "action_payload": {"tool": "lookup_order", "order_id": "ORDER-123"},
        },
    ).json()
    assert client.get("/approvals?status=pending").json()[0]["id"] == approval["id"]
    response = client.post(
        f"/approvals/{approval['id']}/decision",
        json={"decision": "approved", "reviewer_id": "local-reviewer"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert client.get("/").status_code == 200


def test_review_form_decides_approval(tmp_path) -> None:
    service = ApprovalService(Database(f"sqlite:///{tmp_path / 'form.sqlite3'}"))
    client = TestClient(create_app(service))
    workflow = service.create_workflow({"message": "Check ORDER-123"}, "support")
    approval = service.create_approval(
        workflow["id"],
        "order_lookup",
        "v1",
        "tool_call",
        {"tool": "lookup_order", "order_id": "ORDER-123"},
    )
    response = client.post(
        f"/approvals/{approval['id']}/decision",
        data={"decision": "rejected", "reviewer_id": "local-reviewer"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert service.get_approval(approval["id"])["status"] == "rejected"


def test_request_page_starts_approval_gated_support(tmp_path) -> None:
    service = ApprovalService(Database(f"sqlite:///{tmp_path / 'create-form.sqlite3'}"))
    client = TestClient(create_app(service))

    page = client.get("/")
    assert "Start order support" in page.text
    assert "Ask without approval" not in page.text
    assert "class='spinner'" in page.text
    assert "Preparing the next review step" in page.text
    assert "submitted.name=event.submitter.name" in page.text


def test_support_request_runs_two_approval_checkpoints_from_page(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'support-form.sqlite3'}"
    service = ApprovalService(Database(database_url))
    agent = FakeSupportAgent()
    delivery = SimulatedDelivery(service)
    workflow = SupportWorkflow(service, database_url, agent, delivery)
    client = TestClient(create_app(service, support_workflow_factory=lambda: workflow))

    response = client.post(
        "/requests",
        data={
            "request_text": "Check the status of order ORDER-123 and draft a reply.",
            "action": "support",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    first_review_path = response.headers["location"]
    first_approval_id = first_review_path.split("/")[-2]
    assert "ORDER-123" in client.get(first_review_path).text
    workflow_id = service.get_approval(first_approval_id)["workflow_id"]

    first_decision = client.post(
        f"/approvals/{first_approval_id}/decision",
        data={"decision": "approved", "reviewer_id": "local-reviewer"},
        follow_redirects=False,
    )
    assert first_decision.status_code == 303
    second_review_path = first_decision.headers["location"]
    second_approval_id = second_review_path.split("/")[-2]
    assert service.get_approval(second_approval_id)["checkpoint"] == "response_review"

    second_decision = client.post(
        f"/approvals/{second_approval_id}/decision",
        data={"decision": "approved", "reviewer_id": "local-reviewer"},
        follow_redirects=False,
    )
    assert second_decision.headers["location"] == f"/workflows/{workflow_id}/result"
    result_page = client.get(second_decision.headers["location"]).text
    assert "completed" in result_page
    assert "Your order ORDER-123 is shipped." in result_page
    assert result_page.index("Your order ORDER-123 is shipped.") < result_page.index(
        "Your question"
    )
    assert "class='spinner'" in result_page
    assert agent.proposal_count == 1
    assert agent.draft_count == 1
    assert len(delivery.deliveries) == 1


def test_support_request_requires_an_order_id(tmp_path) -> None:
    service = ApprovalService(Database(f"sqlite:///{tmp_path / 'missing-order.sqlite3'}"))
    client = TestClient(create_app(service))

    response = client.post(
        "/requests",
        data={"request_text": "Check my order status", "action": "support"},
    )

    assert response.status_code == 400
    assert "Include an order ID" in response.text
