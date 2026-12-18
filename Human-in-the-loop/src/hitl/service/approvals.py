import json
from typing import Any

from hitl.service.common import create_service
from hitl.service.support import create_support_workflow, print_approval, prompt_decision
from hitl.infrastructure.recovery import RecoveryService


def list_pending() -> None:
    approvals = create_service().list_approvals("pending")
    if not approvals:
        print("No pending approvals.")
        return
    for approval in approvals:
        print(
            f"{approval['id']} | {approval['workflow_id']} | "
            f"{approval['checkpoint']} | pending"
        )


def review_approval(approval_id: str, reviewer_id: str) -> dict[str, Any]:
    service = create_service()
    approval = service.get_approval(approval_id)
    print_approval(approval)
    if approval["status"] != "pending":
        print(f"Approval is already {approval['status']}.")
        return approval

    decision = prompt_decision(approval_id, reviewer_id)
    if decision["action_type"] == "support_action":
        create_support_workflow(service).resume(decision["workflow_id"])
    return service.get_approval(approval_id)


def show_status(workflow_id: str) -> None:
    workflow = create_service().get_workflow(workflow_id)
    print(json.dumps(workflow, indent=2, ensure_ascii=False))


def show_recovery() -> None:
    service = create_service()
    print(json.dumps(RecoveryService(service).snapshot(), indent=2, ensure_ascii=False))
