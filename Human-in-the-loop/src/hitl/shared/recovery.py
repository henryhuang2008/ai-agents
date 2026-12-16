from typing import Any

from hitl.features.approvals.service import ApprovalService


class RecoveryService:
    """Startup inspection for work that needs review or continuation recovery."""

    def __init__(self, approvals: ApprovalService) -> None:
        self.approvals = approvals

    def snapshot(self) -> dict[str, list[dict[str, Any]]]:
        return {
            "pending_approvals": self.approvals.list_approvals("pending"),
            "pending_continuations": self.approvals.list_continuations("pending"),
            "running_continuations": self.approvals.list_continuations("running"),
        }

    def recoverable_workflows(self) -> list[dict[str, Any]]:
        snapshot = self.snapshot()
        workflow_ids = {
            item["workflow_id"]
            for category in snapshot.values()
            for item in category
        }
        return [self.approvals.get_workflow(workflow_id) for workflow_id in workflow_ids]

