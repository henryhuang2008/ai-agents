from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from multi_agent_supervisor.adapters.action_ledger import (
    ActionLedger,
    DuplicateRemedyError,
    IdempotencyConflictError,
)
from multi_agent_supervisor.adapters.fixtures import reference_store
from multi_agent_supervisor.adapters.retail import RecordNotFound
from multi_agent_supervisor.contracts import (
    ActionRequest,
    ApprovalDecision,
    ApprovalRecord,
    CaseRequest,
    Money,
    PolicyOutcome,
    ProposalOutcome,
    RemedyKind,
    ResolutionProposal,
)
from multi_agent_supervisor.domain.actions import (
    ActionExecutionError,
    ActionExecutor,
    ApprovalRequiredError,
)
from multi_agent_supervisor.domain.policy import CaseEvidence, PolicyRules, evaluate_policy


def make_refund(
    *,
    idempotency_key: str = "case-1-refund",
    amount: str = "42.50",
    case_id: str = "case-1",
) -> ActionRequest:
    return ActionRequest(
        idempotency_key=idempotency_key,
        case_id=case_id,
        order_id="ORD-SYN-1001",
        customer_id="CUST-SYN-1001",
        kind=RemedyKind.REFUND,
        amount=Money(amount=Decimal(amount), currency="USD"),
    )


def make_refund_proposal(action: ActionRequest | None = None) -> ResolutionProposal:
    proposal_action = action if action is not None else make_refund()
    return ResolutionProposal(
        proposal_version="v1",
        case_id=proposal_action.case_id,
        order_id=proposal_action.order_id,
        customer_id=proposal_action.customer_id,
        outcome=ProposalOutcome.REFUND,
        rationale="Synthetic evidence supports a refund.",
        action=proposal_action,
    )


def complete_evidence(
    *,
    complete: bool = True,
    conflicting: bool = False,
    prior_remedy_exists: bool = False,
    replacement_available: bool = True,
    replacement_arrival: datetime | None = None,
) -> CaseEvidence:
    return CaseEvidence(
        complete=complete,
        conflicting=conflicting,
        prior_remedy_exists=prior_remedy_exists,
        replacement_available=replacement_available,
        replacement_arrival=replacement_arrival
        or datetime.now(UTC) + timedelta(days=1),
        max_refund_amount=Money(amount=Decimal("100.00"), currency="USD"),
    )


def test_case_request_rejects_naive_deadlines() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        CaseRequest(
            case_id="case-1",
            order_id="order-1",
            customer_id="customer-1",
            message="Missing delivery",
            reference_time=datetime(2026, 1, 1),
            requested_deadline=datetime(2026, 1, 2, tzinfo=UTC),
        )


def test_synthetic_store_enforces_customer_ownership() -> None:
    store = reference_store()
    with pytest.raises(RecordNotFound, match="Order record not found"):
        store.get_payment("CUST-SYN-1002", "ORD-SYN-1001")


def test_policy_escalates_incomplete_or_conflicting_evidence() -> None:
    decision = evaluate_policy(
        make_refund_proposal(),
        complete_evidence(conflicting=True),
        datetime.now(UTC) + timedelta(days=2),
    )
    assert decision.outcome == PolicyOutcome.ESCALATE


def test_policy_enforces_refund_threshold_and_replacement_availability() -> None:
    proposal = make_refund_proposal()
    deadline = datetime.now(UTC) + timedelta(days=2)
    rules = PolicyRules(
        auto_refund_limit=Money(amount=Decimal("42.50"), currency="USD")
    )
    at_limit = evaluate_policy(proposal, complete_evidence(), deadline, rules)
    assert at_limit.outcome == PolicyOutcome.ALLOW

    over_limit_action = make_refund(amount="42.51")
    over_limit = evaluate_policy(
        make_refund_proposal(over_limit_action),
        complete_evidence(),
        deadline,
        rules,
    )
    assert over_limit.outcome == PolicyOutcome.REQUIRES_APPROVAL

    over_payment = evaluate_policy(
        make_refund_proposal(make_refund(amount="100.01")),
        complete_evidence(),
        deadline,
        rules,
    )
    assert over_payment.outcome == PolicyOutcome.DENY

    replacement = ActionRequest(
        idempotency_key="replacement-unavailable",
        case_id="case-2",
        order_id="ORD-SYN-1001",
        customer_id="CUST-SYN-1001",
        kind=RemedyKind.REPLACEMENT,
        sku="SKU-SYN-1001",
        quantity=1,
    )
    replacement_proposal = ResolutionProposal(
        proposal_version="v1",
        case_id="case-2",
        order_id="ORD-SYN-1001",
        customer_id="CUST-SYN-1001",
        outcome=ProposalOutcome.REPLACEMENT,
        rationale="Proposed replacement.",
        action=replacement,
    )
    unavailable = evaluate_policy(
        replacement_proposal,
        complete_evidence(replacement_available=False),
        deadline,
    )
    assert unavailable.outcome == PolicyOutcome.DENY


def test_policy_denies_prior_remedy_and_impossible_deadline() -> None:
    proposal = make_refund_proposal()
    prior_remedy = evaluate_policy(
        proposal,
        complete_evidence(prior_remedy_exists=True),
        datetime.now(UTC) + timedelta(days=2),
    )
    assert prior_remedy.outcome == PolicyOutcome.DENY

    replacement = ActionRequest(
        idempotency_key="case-2-replacement",
        case_id="case-2",
        order_id="ORD-SYN-1001",
        customer_id="CUST-SYN-1001",
        kind=RemedyKind.REPLACEMENT,
        sku="SKU-SYN-1001",
        quantity=1,
    )
    replacement_proposal = ResolutionProposal(
        proposal_version="v1",
        case_id="case-2",
        order_id="ORD-SYN-1001",
        customer_id="CUST-SYN-1001",
        outcome=ProposalOutcome.REPLACEMENT,
        rationale="Proposed replacement.",
        action=replacement,
    )
    deadline = datetime.now(UTC)
    impossible = evaluate_policy(
        replacement_proposal,
        complete_evidence(replacement_arrival=deadline + timedelta(days=1)),
        deadline,
    )
    assert impossible.outcome == PolicyOutcome.DENY
    assert "deadline" in impossible.reason


def test_action_ledger_is_idempotent_and_rejects_conflicts() -> None:
    with ActionLedger() as ledger:
        executor = ActionExecutor(ledger)
        action = make_refund()
        proposal = make_refund_proposal(action)
        decision = evaluate_policy(
            proposal,
            complete_evidence(),
            datetime.now(UTC) + timedelta(days=2),
        )
        approval = ApprovalRecord(
            reviewer_id="trusted-reviewer",
            proposal_version=proposal.proposal_version,
            proposal_fingerprint=proposal.fingerprint(),
            decision=ApprovalDecision.APPROVED,
            recorded_at=datetime.now(UTC),
        )
        original = executor.execute(action, proposal, decision, approval)
        repeated = executor.execute(action, proposal, decision, approval)
        assert repeated.receipt_id == original.receipt_id

        with pytest.raises(IdempotencyConflictError):
            conflict_action = make_refund(amount="17.00")
            conflict_proposal = make_refund_proposal(conflict_action)
            conflict_decision = evaluate_policy(
                conflict_proposal,
                complete_evidence(),
                datetime.now(UTC) + timedelta(days=2),
            )
            conflict_approval = ApprovalRecord(
                reviewer_id="trusted-reviewer",
                proposal_version=conflict_proposal.proposal_version,
                proposal_fingerprint=conflict_proposal.fingerprint(),
                decision=ApprovalDecision.APPROVED,
                recorded_at=datetime.now(UTC),
            )
            executor.execute(
                conflict_action,
                conflict_proposal,
                conflict_decision,
                conflict_approval,
            )

        with pytest.raises(DuplicateRemedyError):
            different_case_action = make_refund(
                idempotency_key="different-key",
                case_id="case-2",
            )
            different_case_proposal = make_refund_proposal(different_case_action)
            different_case_decision = evaluate_policy(
                different_case_proposal,
                complete_evidence(),
                datetime.now(UTC) + timedelta(days=2),
            )
            different_case_approval = ApprovalRecord(
                reviewer_id="trusted-reviewer",
                proposal_version=different_case_proposal.proposal_version,
                proposal_fingerprint=different_case_proposal.fingerprint(),
                decision=ApprovalDecision.APPROVED,
                recorded_at=datetime.now(UTC),
            )
            executor.execute(
                different_case_action,
                different_case_proposal,
                different_case_decision,
                different_case_approval,
            )


def test_action_receipt_survives_ledger_restart(tmp_path: Path) -> None:
    database_path = tmp_path / "actions.sqlite"
    action = make_refund()
    proposal = make_refund_proposal(action)
    decision = evaluate_policy(
        proposal,
        complete_evidence(),
        datetime.now(UTC) + timedelta(days=2),
    )
    approval = ApprovalRecord(
        reviewer_id="trusted-reviewer",
        proposal_version=proposal.proposal_version,
        proposal_fingerprint=proposal.fingerprint(),
        decision=ApprovalDecision.APPROVED,
        recorded_at=datetime.now(UTC),
    )

    with ActionLedger(database_path) as ledger:
        original = ActionExecutor(ledger).execute(action, proposal, decision, approval)
    with ActionLedger(database_path) as reopened_ledger:
        repeated = ActionExecutor(reopened_ledger).execute(
            action,
            proposal,
            decision,
            approval,
        )
    assert repeated.receipt_id == original.receipt_id


def test_executor_requires_exact_approval() -> None:
    action = make_refund()
    proposal = make_refund_proposal(action)
    decision = evaluate_policy(
        proposal,
        complete_evidence(),
        datetime.now(UTC) + timedelta(days=2),
    )
    assert decision.approval_required is True

    with ActionLedger() as ledger:
        executor = ActionExecutor(ledger)
        with pytest.raises(ApprovalRequiredError, match="requires human approval"):
            executor.execute(action, proposal, decision)

        approval = ApprovalRecord(
            reviewer_id="trusted-reviewer",
            proposal_version=proposal.proposal_version,
            proposal_fingerprint=proposal.fingerprint(),
            decision=ApprovalDecision.APPROVED,
            recorded_at=datetime.now(UTC),
        )
        receipt = executor.execute(action, proposal, decision, approval)
        assert receipt.action == action

        changed_proposal = proposal.model_copy(
            update={"rationale": "Changed proposal after review."}
        )
        with pytest.raises(ActionExecutionError, match="Policy decision"):
            executor.execute(action, changed_proposal, decision, approval)

        updated_decision = evaluate_policy(
            changed_proposal,
            complete_evidence(),
            datetime.now(UTC) + timedelta(days=2),
        )
        with pytest.raises(ApprovalRequiredError, match="does not match"):
            executor.execute(action, changed_proposal, updated_decision, approval)


def test_action_contract_requires_consistent_remedy_fields() -> None:
    with pytest.raises(ValidationError, match="requires a SKU"):
        ActionRequest(
            idempotency_key="replacement",
            case_id="case-1",
            order_id="order-1",
            customer_id="customer-1",
            kind=RemedyKind.REPLACEMENT,
            amount=Money(amount=Decimal("5.00"), currency="USD"),
        )
