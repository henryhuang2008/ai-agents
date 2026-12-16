from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from multi_agent_supervisor.contracts import (
    Money,
    PolicyDecision,
    PolicyOutcome,
    ProposalOutcome,
    RemedyKind,
    ResolutionProposal,
)


@dataclass(frozen=True)
class CaseEvidence:
    complete: bool
    conflicting: bool
    prior_remedy_exists: bool
    replacement_available: bool
    replacement_arrival: datetime | None
    max_refund_amount: Money


@dataclass(frozen=True)
class PolicyRules:
    auto_refund_limit: Money = Money(amount=Decimal("0"), currency="USD")


def evaluate_policy(
    proposal: ResolutionProposal,
    evidence: CaseEvidence,
    requested_deadline: datetime,
    rules: PolicyRules = PolicyRules(),
) -> PolicyDecision:
    if requested_deadline.tzinfo is None or requested_deadline.utcoffset() is None:
        raise ValueError("Requested deadline must be timezone-aware.")

    def decision(
        outcome: PolicyOutcome,
        reason: str,
        rule_ids: tuple[str, ...],
        approval_required: bool = False,
    ) -> PolicyDecision:
        return PolicyDecision(
            outcome=outcome,
            reason=reason,
            rule_ids=rule_ids,
            approval_required=approval_required,
            proposal_version=proposal.proposal_version,
            proposal_fingerprint=proposal.fingerprint(),
        )

    if proposal.outcome == ProposalOutcome.REQUEST_INFORMATION:
        return decision(
            PolicyOutcome.REQUEST_INFORMATION,
            "Required information is not available to resolve the case.",
            ("INPUTS_REQUIRED",),
        )
    if proposal.outcome == ProposalOutcome.ESCALATE:
        return decision(
            PolicyOutcome.ESCALATE,
            "The proposal explicitly requests human escalation.",
            ("HUMAN_ESCALATION",),
        )
    if proposal.outcome == ProposalOutcome.NO_ACTION:
        return decision(
            PolicyOutcome.ALLOW,
            "No remedy action was proposed.",
            ("NO_ACTION",),
        )
    if not evidence.complete or evidence.conflicting:
        return decision(
            PolicyOutcome.ESCALATE,
            "Evidence is incomplete or conflicting; a remedy cannot be authorized.",
            ("EVIDENCE_UNRESOLVED",),
        )
    if evidence.prior_remedy_exists:
        return decision(
            PolicyOutcome.DENY,
            "A prior remedy exists for this order.",
            ("DUPLICATE_REMEDY",),
        )

    action = proposal.action
    if action is None:
        raise ValueError("Remedy proposal is missing its validated action.")

    if action.kind == RemedyKind.REFUND:
        if action.amount is None:
            raise ValueError("Refund proposal is missing its amount.")
        if action.amount.currency != evidence.max_refund_amount.currency:
            raise ValueError("Refund and verified payment currencies must match.")
        if action.amount.amount > evidence.max_refund_amount.amount:
            return decision(
                PolicyOutcome.DENY,
                "Refund exceeds the verified payment amount.",
                ("REFUND_EXCEEDS_PAYMENT",),
            )
        if action.amount.currency != rules.auto_refund_limit.currency:
            raise ValueError("Refund and approval threshold currencies must match.")
        if action.amount.amount <= rules.auto_refund_limit.amount:
            return decision(
                PolicyOutcome.ALLOW,
                "Refund is within the configured automatic approval limit.",
                ("REFUND_WITHIN_AUTO_LIMIT",),
            )
        return decision(
            PolicyOutcome.REQUIRES_APPROVAL,
            "Refund exceeds the configured automatic approval limit.",
            ("REFUND_REQUIRES_APPROVAL",),
            approval_required=True,
        )

    if not evidence.replacement_available:
        return decision(
            PolicyOutcome.DENY,
            "A replacement is not available in inventory.",
            ("REPLACEMENT_UNAVAILABLE",),
        )
    if evidence.replacement_arrival is None:
        return decision(
            PolicyOutcome.ESCALATE,
            "Replacement arrival evidence is unavailable.",
            ("ARRIVAL_UNKNOWN",),
        )
    if (
        evidence.replacement_arrival.tzinfo is None
        or evidence.replacement_arrival.utcoffset() is None
    ):
        raise ValueError("Replacement arrival must be timezone-aware.")
    if evidence.replacement_arrival > requested_deadline:
        return decision(
            PolicyOutcome.DENY,
            "The replacement cannot meet the requested deadline.",
            ("DEADLINE_UNFEASIBLE",),
        )
    return decision(
        PolicyOutcome.REQUIRES_APPROVAL,
        "Replacement remedies require human approval.",
        ("REPLACEMENT_REQUIRES_APPROVAL",),
        approval_required=True,
    )
