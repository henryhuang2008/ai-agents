"""Application entry point for a case investigation and proposed resolution."""

from collections.abc import Callable

from langchain_core.language_models import BaseChatModel
from pydantic import Field

from multi_agent_supervisor.adapters.fixtures import reference_store
from multi_agent_supervisor.adapters.retail import PaymentStatus, RecordNotFound, RetailDataAdapter
from multi_agent_supervisor.agents.runtime import CaseBudget, InvestigationError
from multi_agent_supervisor.agents.supervisor import run_supervisor
from multi_agent_supervisor.contracts import (
    CaseRequest,
    CaseState,
    Contract,
    PolicyDecision,
    PolicyOutcome,
    ResolutionProposal,
    SpecialistName,
    SpecialistResult,
    SpecialistStatus,
)
from multi_agent_supervisor.domain.policy import CaseEvidence, evaluate_policy
from multi_agent_supervisor.llm import create_chat_model
from multi_agent_supervisor.settings import Settings


class CaseAnalysis(Contract):
    case_id: str
    state: CaseState
    specialists: dict[SpecialistName, SpecialistResult]
    proposal: ResolutionProposal
    policy: PolicyDecision
    model_calls: int = Field(ge=0)


def run_case(
    case: CaseRequest,
    *,
    settings: Settings | None = None,
    store: RetailDataAdapter | None = None,
    model: BaseChatModel | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> CaseAnalysis:
    """Investigate through subagents and evaluate policy without executing actions."""
    settings = settings if settings is not None else Settings()
    store = store if store is not None else reference_store()
    order = store.get_order(case.customer_id, case.order_id)
    # Application middleware owns retries so each provider attempt consumes the shared budget.
    model = (
        model
        if model is not None
        else create_chat_model(settings.model_copy(update={"max_retries": 0}))
    )
    budget = CaseBudget(settings.max_model_calls_per_case, settings.case_timeout_seconds)
    proposal, specialists = run_supervisor(
        case, store=store, model=model, budget=budget, settings=settings, on_progress=on_progress
    )
    if proposal.action is not None:
        action = proposal.action
        expected_key = f"{case.case_id}:{proposal.proposal_version}:{proposal.outcome.value}"
        if action.idempotency_key != expected_key:
            raise InvestigationError("The proposed action has an invalid idempotency key.")
        if action.sku is not None and (
            action.sku != order.sku or action.quantity != order.quantity
        ):
            raise InvestigationError("The proposed replacement does not match the verified order.")
    try:
        payment = store.get_payment(case.customer_id, case.order_id)
    except RecordNotFound:
        payment = None
    try:
        inventory = store.get_inventory(case.customer_id, case.order_id, order.sku)
    except RecordNotFound:
        inventory = None
    evidence = CaseEvidence(
        complete=payment is not None
        and inventory is not None
        and set(specialists) == set(SpecialistName)
        and all(result.status == SpecialistStatus.COMPLETE for result in specialists.values()),
        conflicting=any(result.uncertainties for result in specialists.values()),
        prior_remedy_exists=payment is not None
        and (payment.prior_remedy or payment.status == PaymentStatus.REFUNDED),
        replacement_available=inventory is not None
        and inventory.available_quantity >= order.quantity,
        replacement_arrival=inventory.estimated_arrival if inventory is not None else None,
        max_refund_amount=payment.amount if payment is not None else order.total,
    )
    policy = evaluate_policy(proposal, evidence, case.requested_deadline)
    state = {
        PolicyOutcome.ALLOW: CaseState.COMPLETED,
        PolicyOutcome.REQUIRES_APPROVAL: CaseState.AWAITING_REVIEW,
        PolicyOutcome.ESCALATE: CaseState.ESCALATED,
        PolicyOutcome.REQUEST_INFORMATION: CaseState.NEEDS_INFORMATION,
        PolicyOutcome.DENY: CaseState.REJECTED,
    }[policy.outcome]
    return CaseAnalysis(
        case_id=case.case_id,
        state=state,
        specialists=specialists,
        proposal=proposal,
        policy=policy,
        model_calls=budget.calls,
    )
