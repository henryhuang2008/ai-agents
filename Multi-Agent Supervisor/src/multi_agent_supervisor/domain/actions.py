from typing import Protocol

from multi_agent_supervisor.contracts import (
    ActionReceipt,
    ActionRequest,
    ApprovalDecision,
    ApprovalRecord,
    PolicyDecision,
    PolicyOutcome,
    ResolutionProposal,
)


class ActionExecutionError(RuntimeError):
    """Base error for rejected or conflicting simulated actions."""


class ApprovalRequiredError(ActionExecutionError):
    """Raised when an action lacks approval for its exact proposal."""


class ActionLedgerPort(Protocol):
    def _record(self, action: ActionRequest) -> ActionReceipt: ...


class ActionExecutor:
    def __init__(self, ledger: ActionLedgerPort) -> None:
        self._ledger = ledger

    def execute(
        self,
        action: ActionRequest,
        proposal: ResolutionProposal,
        policy: PolicyDecision,
        approval: ApprovalRecord | None = None,
    ) -> ActionReceipt:
        if proposal.action != action:
            raise ApprovalRequiredError("Action does not match the stored proposal.")
        if (
            policy.proposal_version != proposal.proposal_version
            or policy.proposal_fingerprint != proposal.fingerprint()
        ):
            raise ActionExecutionError(
                "Policy decision does not match the current proposal version and content."
            )
        if policy.outcome not in (
            PolicyOutcome.ALLOW,
            PolicyOutcome.REQUIRES_APPROVAL,
        ):
            raise ActionExecutionError(
                f"Policy outcome {policy.outcome.value!r} does not permit execution."
            )
        if (
            policy.outcome == PolicyOutcome.REQUIRES_APPROVAL
            and not policy.approval_required
        ):
            raise ActionExecutionError(
                "A requires-approval policy decision must request approval."
            )
        if policy.approval_required and approval is None:
            raise ApprovalRequiredError("This action requires human approval.")
        if approval is not None:
            if approval.decision != ApprovalDecision.APPROVED:
                raise ApprovalRequiredError("The proposal was not approved.")
            if (
                approval.proposal_version != proposal.proposal_version
                or approval.proposal_fingerprint != proposal.fingerprint()
            ):
                raise ApprovalRequiredError(
                    "Approval does not match the current proposal version and content."
                )
        return self._ledger._record(action)
