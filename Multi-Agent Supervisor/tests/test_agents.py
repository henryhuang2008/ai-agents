from collections.abc import Sequence
from datetime import timedelta
from typing import Any, Self

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from multi_agent_supervisor.adapters.fixtures import reference_case
from multi_agent_supervisor.adapters.retail import RecordNotFound
from multi_agent_supervisor.agents.runtime import CaseBudget, InvestigationError
from multi_agent_supervisor.application import run_case
from multi_agent_supervisor.contracts import (
    ActionRequest,
    CaseRequest,
    CaseState,
    EvidenceRef,
    PolicyOutcome,
    ProposalOutcome,
    RemedyKind,
    ResolutionProposal,
    SpecialistName,
    SpecialistResult,
    SpecialistStatus,
)
from multi_agent_supervisor.settings import Settings


class ScriptedModel(BaseChatModel):
    """Exercise actual LangChain graphs and tool dispatch without network requests."""

    responses: dict[str, list[AIMessage]]
    seen: list[str] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "scripted-retail-model"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> Self:
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        prompt = str(messages[0].content)
        role = next(
            (role.value for role in SpecialistName if f"the {role.value} specialist" in prompt),
            "supervisor",
        )
        self.seen.append(role)
        assert self.responses[role], f"Unexpected extra {role} model call"
        return ChatResult(generations=[ChatGeneration(message=self.responses[role].pop(0))])


def structured_message(name: str, value: dict[str, Any]) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"id": f"output-{name}", "name": name, "args": value}])


def evidence(source: str, case: CaseRequest) -> EvidenceRef:
    return EvidenceRef(
        source=source,
        record_id="SKU-SYN-1001" if source == "inventory" else case.order_id,
        detail="Read-only lookup for the authorized case.",
    )


def scripted_model(case: CaseRequest, *, uncertain: bool = False) -> ScriptedModel:
    sources = {
        SpecialistName.SUPPORT: ("orders",),
        SpecialistName.LOGISTICS: ("delivery", "inventory"),
        SpecialistName.PAYMENTS: ("payments",),
    }
    lookups = {
        "orders": "lookup_order",
        "delivery": "lookup_delivery",
        "inventory": "lookup_inventory",
        "payments": "lookup_payment",
    }
    responses: dict[str, list[AIMessage]] = {}
    for role, required in sources.items():
        result = SpecialistResult(
            task_id=f"{case.case_id}:{role.value}",
            status=SpecialistStatus.COMPLETE,
            findings=(f"Verified {role.value} facts from synthetic records.",),
            evidence=tuple(evidence(source, case) for source in required),
            uncertainties=("Receipt is disputed.",) if uncertain else (),
        )
        responses[role.value] = [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": f"read-{source}", "name": lookups[source], "args": {}}
                    for source in required
                ],
            ),
            structured_message("SpecialistResult", result.model_dump(mode="json")),
        ]
    proposal = ResolutionProposal(
        proposal_version="v1",
        case_id=case.case_id,
        order_id=case.order_id,
        customer_id=case.customer_id,
        outcome=ProposalOutcome.REPLACEMENT,
        rationale="A replacement is available before the deadline; human review is required.",
        evidence=tuple(evidence(source, case) for values in sources.values() for source in values),
        action=ActionRequest(
            idempotency_key=f"{case.case_id}:v1:replacement",
            case_id=case.case_id,
            order_id=case.order_id,
            customer_id=case.customer_id,
            kind=RemedyKind.REPLACEMENT,
            sku="SKU-SYN-1001",
            quantity=1,
        ),
    )
    responses["supervisor"] = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "id": f"delegate-{role.value}",
                    "name": f"ask_{role.value}",
                    "args": {"question": f"Investigate {role.value} facts."},
                }
                for role in SpecialistName
            ],
        ),
        structured_message("ResolutionProposal", proposal.model_dump(mode="json")),
    ]
    return ScriptedModel(responses=responses)


def test_supervisor_delegates_to_all_subagents_and_returns_reviewable_proposal() -> None:
    case = reference_case()
    model = scripted_model(case)
    result = run_case(case, settings=Settings(_env_file=None), model=model)
    assert set(result.specialists) == set(SpecialistName)
    assert set(model.seen) == {"supervisor", "support", "logistics", "payments"}
    assert result.model_calls == 8
    assert result.state == CaseState.AWAITING_REVIEW
    assert result.policy.outcome == PolicyOutcome.REQUIRES_APPROVAL
    assert result.proposal.action is not None
    assert result.proposal.action.sku == "SKU-SYN-1001"


def test_uncertain_evidence_escalates_instead_of_authorizing_remedy() -> None:
    case = reference_case()
    result = run_case(case, model=scripted_model(case, uncertain=True))
    assert result.state == CaseState.ESCALATED
    assert result.policy.outcome == PolicyOutcome.ESCALATE


def test_customer_scope_is_checked_before_any_model_call() -> None:
    case = reference_case().model_copy(update={"customer_id": "another-customer"})
    model = scripted_model(case)
    with pytest.raises(RecordNotFound):
        run_case(case, model=model)
    assert model.seen == []


def test_subagent_cannot_cite_unretrieved_evidence() -> None:
    case = reference_case()
    model = scripted_model(case)
    arguments = model.responses["support"][1].tool_calls[0]["args"]
    arguments["evidence"][0]["record_id"] = "invented-record"
    with pytest.raises(InvestigationError, match="did not retrieve"):
        run_case(case, model=model)


def test_shared_budget_includes_subagent_calls() -> None:
    case = reference_case()
    with pytest.raises(InvestigationError, match="budget was exhausted"):
        run_case(
            case,
            settings=Settings(max_model_calls_per_case=2, _env_file=None),
            model=scripted_model(case),
        )


def test_expired_case_budget_does_not_allow_model_work() -> None:
    budget = CaseBudget(10, 1, started_at=0)
    with pytest.raises(InvestigationError, match="deadline"):
        budget.consume("support", 6)
    assert budget.calls == 0


def test_impossible_replacement_deadline_is_rejected_by_policy() -> None:
    case = reference_case()
    case = case.model_copy(update={"requested_deadline": case.reference_time + timedelta(hours=1)})
    result = run_case(case, model=scripted_model(case))
    assert result.state == CaseState.REJECTED
    assert "DEADLINE_UNFEASIBLE" in result.policy.rule_ids


def test_invalid_structured_output_is_repaired_once() -> None:
    case = reference_case()
    model = scripted_model(case)
    model.responses["support"].insert(1, structured_message("SpecialistResult", {"status": "bad"}))
    result = run_case(case, model=model)
    assert result.model_calls == 9
    assert result.state == CaseState.AWAITING_REVIEW


def test_repeated_invalid_structured_output_stops_after_one_repair() -> None:
    case = reference_case()
    model = scripted_model(case)
    for _ in range(2):
        model.responses["support"].insert(
            1, structured_message("SpecialistResult", {"status": "bad"})
        )
    with pytest.raises(InvestigationError, match="one repair"):
        run_case(case, model=model)


def test_supervisor_cannot_propose_remedy_without_specialist_investigation() -> None:
    case = reference_case()
    model = scripted_model(case)
    model.responses["supervisor"].pop(0)
    with pytest.raises(InvestigationError, match="did not retrieve|three completed"):
        run_case(case, model=model)


def test_duplicate_delegation_reuses_completed_specialist_result() -> None:
    case = reference_case()
    model = scripted_model(case)
    model.responses["supervisor"][0].tool_calls.append(
        {
            "id": "support-again",
            "name": "ask_support",
            "type": "tool_call",
            "args": {"question": "Check again."},
        }
    )
    result = run_case(case, model=model)
    assert model.seen.count("support") == 2
    assert result.model_calls == 8


def test_incomplete_specialist_prevents_a_model_proposed_remedy() -> None:
    case = reference_case()
    model = scripted_model(case)
    arguments = model.responses["support"][1].tool_calls[0]["args"]
    arguments["status"] = "needs_information"
    arguments["missing_inputs"] = ["Carrier proof of delivery is unavailable."]
    result = run_case(case, model=model)
    assert result.state == CaseState.NEEDS_INFORMATION
    assert result.proposal.outcome == ProposalOutcome.REQUEST_INFORMATION
    assert result.proposal.action is None
