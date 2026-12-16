import json
from datetime import datetime, timezone
from typing import Any

from hitl.features.approvals.service import ApprovalService, ProposalMismatch
from hitl.features.support.tools.orders import lookup_order
from hitl.shared.persistence.database import Database


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ScriptCheckpointRunner:
    """Runs fixed, saved steps without importing LangChain or LangGraph."""

    def __init__(self, database: Database, approvals: ApprovalService) -> None:
        self.database = database
        self.approvals = approvals

    def start(self, order_id: str, workflow_id: str | None = None) -> dict[str, Any]:
        workflow = self.approvals.create_workflow(
            {"order_id": order_id},
            "script_checkpoint",
            workflow_id,
        )
        self._save_progress(
            workflow["id"],
            "support_checkpoint_script",
            "v1",
            {"order_id": order_id},
            "lookup_review",
            [],
            {},
        )
        return self.resume(workflow["id"])

    def resume(self, workflow_id: str) -> dict[str, Any]:
        progress = self._get_progress(workflow_id)
        if progress["current_step"] == "lookup_review":
            return self._lookup_review(progress)
        if progress["current_step"] == "response_review":
            return self._response_review(progress)
        if progress["current_step"] == "completed":
            return {"status": "completed", "outputs": progress["outputs"]}
        raise RuntimeError(f"Unknown script step: {progress['current_step']}")

    def _lookup_review(self, progress: dict[str, Any]) -> dict[str, Any]:
        workflow_id = progress["workflow_id"]
        payload = {
            "step": "lookup_order",
            "order_id": progress["arguments"]["order_id"],
            "reason": "Read the mock order before preparing the fixed reply.",
        }
        approval = self._approval_or_create(workflow_id, "lookup_review", payload)
        if approval["status"] == "pending":
            return {"status": "waiting_for_approval", "approval": approval}
        if approval["status"] == "rejected":
            self.approvals.set_workflow_status(
                workflow_id,
                "rejected",
                "lookup_review",
                {"reason": "Script lookup rejected"},
            )
            return {"status": "rejected"}
        continuation = self.approvals.claim_continuation(
            approval["id"], approval["proposal_version"], payload
        )
        order = lookup_order(progress["arguments"]["order_id"]).model_dump()
        self.approvals.finish_continuation(continuation["id"], result=order)
        outputs = {**progress["outputs"], "order": order}
        self._save_progress(
            workflow_id,
            progress["script_id"],
            progress["script_version"],
            progress["arguments"],
            "response_review",
            ["lookup_order"],
            outputs,
        )
        return self._response_review(self._get_progress(workflow_id))

    def _response_review(self, progress: dict[str, Any]) -> dict[str, Any]:
        workflow_id = progress["workflow_id"]
        order = progress["outputs"]["order"]
        reply = (
            f"Your order {order['order_id']} is currently {order['status']}. "
            f"The item is {order['item']}."
        )
        payload = {
            "step": "simulate_delivery",
            "reply": reply,
            "reason": "Approve the exact fixed reply before simulated delivery.",
        }
        approval = self._approval_or_create(workflow_id, "response_review", payload)
        if approval["status"] == "pending":
            return {"status": "waiting_for_approval", "approval": approval}
        if approval["status"] == "rejected":
            self.approvals.set_workflow_status(
                workflow_id,
                "rejected",
                "response_review",
                {"reason": "Script response rejected"},
            )
            return {"status": "rejected"}
        continuation = self.approvals.claim_continuation(
            approval["id"], approval["proposal_version"], payload
        )
        result = self.approvals.record_simulated_delivery(
            continuation["id"],
            workflow_id,
            {"status": "simulated", "reply": reply},
        )["payload"]
        self.approvals.finish_continuation(continuation["id"], result=result)
        self._save_progress(
            workflow_id,
            progress["script_id"],
            progress["script_version"],
            progress["arguments"],
            "completed",
            ["lookup_order", "simulate_delivery"],
            {**progress["outputs"], "reply": reply, "delivery": result},
        )
        self.approvals.set_workflow_status(workflow_id, "completed", "finish", result)
        return {"status": "completed", "outputs": self._get_progress(workflow_id)["outputs"]}

    def _approval_or_create(
        self,
        workflow_id: str,
        checkpoint: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        existing = [
            item
            for item in self.approvals.list_approvals()
            if item["workflow_id"] == workflow_id and item["checkpoint"] == checkpoint
        ]
        if existing:
            return max(existing, key=lambda item: item["created_at"])
        return self.approvals.create_approval(
            workflow_id,
            checkpoint,
            "v1",
            "script_step",
            payload,
            {"runner": "script_checkpoint", "workflow_id": workflow_id},
        )

    def _get_progress(self, workflow_id: str) -> dict[str, Any]:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM script_progress WHERE workflow_id = ?", (workflow_id,)
            ).fetchone()
        if row is None:
            raise ProposalMismatch(f"Missing script progress: {workflow_id}")
        return {
            **dict(row),
            "arguments": json.loads(row["arguments"]),
            "completed_steps": json.loads(row["completed_steps"]),
            "outputs": json.loads(row["outputs"]),
        }

    def _save_progress(
        self,
        workflow_id: str,
        script_id: str,
        script_version: str,
        arguments: dict[str, Any],
        current_step: str,
        completed_steps: list[str],
        outputs: dict[str, Any],
    ) -> None:
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO script_progress
                (workflow_id, script_id, script_version, arguments, current_step,
                 completed_steps, outputs, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(workflow_id) DO UPDATE SET
                    current_step = excluded.current_step,
                    completed_steps = excluded.completed_steps,
                    outputs = excluded.outputs,
                    updated_at = excluded.updated_at
                """,
                (
                    workflow_id,
                    script_id,
                    script_version,
                    json.dumps(arguments, sort_keys=True),
                    current_step,
                    json.dumps(completed_steps, sort_keys=True),
                    json.dumps(outputs, sort_keys=True),
                    _now(),
                ),
            )
