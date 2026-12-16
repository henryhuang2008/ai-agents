import hashlib
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hitl.features.approvals.service import ApprovalService, ProposalMismatch
from hitl.shared.persistence.database import Database


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass(frozen=True)
class ScriptInvocation:
    script_id: str
    script_path: Path
    arguments: tuple[str, ...]
    context: dict[str, str]
    version: str

    @classmethod
    def from_file(
        cls,
        script_id: str,
        script_path: Path,
        arguments: tuple[str, ...] = (),
        context: dict[str, str] | None = None,
    ) -> "ScriptInvocation":
        return cls(script_id, script_path, arguments, context or {}, file_hash(script_path))

    def payload(self) -> dict[str, Any]:
        return {
            "script_id": self.script_id,
            "script_version": self.version,
            "script_path": str(self.script_path.resolve()),
            "arguments": list(self.arguments),
            "context": self.context,
        }


class ScriptLaunchRunner:
    def __init__(self, approvals: ApprovalService) -> None:
        self.approvals = approvals

    def register(
        self,
        invocation: ScriptInvocation,
        workflow_id: str | None = None,
    ) -> dict[str, Any]:
        workflow = self.approvals.create_workflow(
            {"script_id": invocation.script_id, "arguments": list(invocation.arguments)},
            "script_launch",
            workflow_id,
        )
        approval = self.approvals.create_approval(
            workflow["id"],
            "script_launch",
            invocation.version,
            "script_invocation",
            invocation.payload(),
            {"runner": "local_subprocess", "workflow_id": workflow["id"]},
        )
        return {"workflow": workflow, "approval": approval}

    def run(
        self,
        workflow_id: str,
        invocation: ScriptInvocation,
    ) -> dict[str, Any]:
        approval = self._approval(workflow_id)
        if approval["status"] == "pending":
            return {"status": "waiting_for_approval", "approval": approval}
        if approval["status"] == "rejected":
            self.approvals.set_workflow_status(
                workflow_id,
                "rejected",
                "script_launch",
                {"reason": "Script invocation rejected"},
            )
            return {"status": "rejected"}
        payload = invocation.payload()
        if approval["proposal_version"] != invocation.version or approval["action_payload"] != payload:
            raise ProposalMismatch("Script changed after approval; fresh approval is required")
        continuation = self.approvals.claim_continuation(
            approval["id"],
            approval["proposal_version"],
            payload,
        )
        if continuation["status"] == "completed":
            return {"status": "completed", "result": continuation["result"]}
        if continuation["status"] == "failed":
            return {"status": "failed", "result": continuation["result"]}
        try:
            completed = subprocess.run(
                [sys.executable, str(invocation.script_path), *invocation.arguments],
                capture_output=True,
                text=True,
                check=False,
                env={**os.environ, **invocation.context},
            )
            result = {
                "exit_code": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
            if completed.returncode != 0:
                self.approvals.finish_continuation(
                    continuation["id"],
                    result=result,
                    error=f"Script exited with status {completed.returncode}",
                )
                return {"status": "failed", "result": result}
            self.approvals.finish_continuation(continuation["id"], result=result)
            self.approvals.set_workflow_status(workflow_id, "completed", "finish", result)
            return {"status": "completed", "result": result}
        except OSError as error:
            self.approvals.finish_continuation(continuation["id"], error=str(error))
            self.approvals.set_workflow_status(
                workflow_id, "failed", "script_launch", {"error": str(error)}
            )
            raise

    def _approval(self, workflow_id: str) -> dict[str, Any]:
        approvals = [
            item
            for item in self.approvals.list_approvals()
            if item["workflow_id"] == workflow_id and item["checkpoint"] == "script_launch"
        ]
        if not approvals:
            raise ProposalMismatch("Missing script launch approval")
        return max(approvals, key=lambda item: item["created_at"])

