import json
import re
from typing import Any

from hitl.service.common import create_service
from hitl.config import get_settings
from hitl.approvals.service import ApprovalService
from hitl.support.agent import DeepSeekSupportAgent
from hitl.support.workflow import SimulatedDelivery, SupportWorkflow
from hitl.infrastructure.deepseek import DeepSeekClient, DeepSeekConfigurationError

ORDER_ID_PATTERN = re.compile(r"\bORDER-[A-Z0-9-]+\b", re.IGNORECASE)


def extract_order_id(request: str) -> str | None:
    match = ORDER_ID_PATTERN.search(request)
    return match.group(0).upper() if match else None


def create_support_workflow(service: ApprovalService) -> SupportWorkflow:
    settings = get_settings()
    return SupportWorkflow(
        service,
        settings.database_url,
        DeepSeekSupportAgent(DeepSeekClient(settings)),
        SimulatedDelivery(service),
    )


def run_support(request: str, reviewer_id: str) -> dict[str, Any]:
    order_id = extract_order_id(request)
    if order_id is None:
        raise ValueError("Include an order ID such as ORDER-123.")

    service = create_service()
    workflow = create_support_workflow(service)

    try:
        result = workflow.start(request, order_id)
    except DeepSeekConfigurationError as error:
        raise RuntimeError(str(error)) from error

    while result["waiting"]:
        interrupt = result["interrupts"][0]
        approval = service.get_approval(interrupt["approval_id"])
        print_approval(approval)
        prompt_decision(approval["id"], reviewer_id)
        result = workflow.resume(approval["workflow_id"])

    workflow_record = result["workflow"]
    outcome = workflow_record.get("outcome")
    print(f"\nWorkflow: {workflow_record['id']}")
    print(f"Status: {workflow_record['status']}")

    if isinstance(outcome, dict) and isinstance(outcome.get("reply"), str):
        print("Reply:")
        print(outcome["reply"])
    elif outcome is not None:
        print(json.dumps(outcome, indent=2, ensure_ascii=False))

    return workflow_record


def print_approval(approval: dict[str, Any]) -> None:
    print(f"\nApproval required: {approval['id']}")
    print(f"Checkpoint: {approval['checkpoint']}")
    print(f"Workflow: {approval['workflow_id']}")
    print("Proposed action:")
    print(json.dumps(approval["action_payload"], indent=2, ensure_ascii=False))


def prompt_decision(approval_id: str, reviewer_id: str) -> dict[str, Any]:
    while True:
        decision = input("Decision (approved/rejected): ").strip().lower()
        if decision in {"approved", "rejected"}:
            break
        print("Enter approved or rejected.")

    note = input("Decision note (optional): ").strip() or None
    return create_service().decide(approval_id, decision, reviewer_id, note)
