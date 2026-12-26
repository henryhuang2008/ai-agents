from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from pydantic import JsonValue, ValidationError

from react_support.agent.state import (
    Confirmation,
    PendingProposal,
    Replacement,
    SessionResponse,
    SessionState,
    ToolTrace,
)
from react_support.llm.schemas import ChatMessage, ChatResult, TokenUsage
from react_support.models.business_models import DeliveryEstimate, Inventory, Order, OrderItem
from react_support.rag.schemas import PolicyCitation
from react_support.tools.schemas import ToolError, ToolResult


def test_typed_tool_result_json_round_trip(order_item: OrderItem, instant: datetime) -> None:
    order = Order(
        order_id="ORD-1",
        customer_id="CUST-1",
        status="delivered",
        region="CN",
        items=(order_item,),
        purchased_at=instant - timedelta(days=2),
        delivered_at=instant - timedelta(days=1),
    )
    result = ToolResult[Order].success(order)
    restored = ToolResult[Order].model_validate_json(result.model_dump_json())
    assert restored == result
    assert isinstance(restored.data, Order)


@pytest.mark.parametrize(
    "payload",
    [
        {"ok": True},
        {"ok": False},
        {"ok": True, "data": {}, "error": {"code": "failed", "message": "Unavailable"}},
        {"ok": False, "data": {}, "error": {"code": "failed", "message": "Unavailable"}},
    ],
)
def test_tool_result_rejects_ambiguous_outcomes(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ToolResult[dict].model_validate(payload)


def test_failure_preserves_machine_readable_error() -> None:
    result = ToolResult[dict].failure(
        ToolError(code="timeout", message="Please retry later.", retryable=True)
    )
    assert not result.ok
    assert result.error.code == "timeout"
    assert result.error.retryable
    assert result.data is None


def test_chat_result_accepts_missing_usage_but_rejects_native_tool_payloads() -> None:
    result = ChatResult(text="Final Answer: Hello", provider="deepseek", model="demo-model")
    assert result.usage is None
    with pytest.raises(ValidationError):
        ChatMessage(role="assistant", content="Action: get_order", tool_calls=[])
    with pytest.raises(ValidationError):
        ChatMessage(role="tool", content="Observation: {}")


@pytest.mark.parametrize(
    "usage", [{"input_tokens": -1}, {"output_tokens": -1}, {"total_tokens": -1}]
)
def test_usage_rejects_negative_counts(usage: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        TokenUsage(**usage)


@pytest.mark.parametrize("text", ["", " \t "])
def test_chat_result_requires_text(text: str) -> None:
    with pytest.raises(ValidationError):
        ChatResult(text=text, provider="deepseek", model="demo-model")


@pytest.mark.parametrize("duration", [-1, float("inf"), float("nan")])
def test_chat_result_requires_finite_nonnegative_timing(duration: float) -> None:
    with pytest.raises(ValidationError):
        ChatResult(text="Hello", provider="deepseek", model="demo-model", duration_ms=duration)


@pytest.mark.parametrize(
    "changes",
    [
        {"delivered_at": None},
        {"delivered_at": "2026-12-01T00:00:00Z"},
        {"purchased_at": "2026-12-05T00:00:00"},
        {"status": "shipped"},
    ],
)
def test_order_rejects_inconsistent_or_naive_timestamps(
    changes: dict[str, object], order_item: OrderItem, instant: datetime
) -> None:
    payload = {
        "order_id": "ORD-1",
        "customer_id": "CUST-1",
        "status": "delivered",
        "region": "CN",
        "items": (order_item,),
        "purchased_at": instant - timedelta(days=2),
        "delivered_at": instant - timedelta(days=1),
        **changes,
    }
    with pytest.raises(ValidationError):
        Order.model_validate(payload)


def test_order_rejects_duplicate_item_ids(order_item: OrderItem, instant: datetime) -> None:
    with pytest.raises(ValidationError, match="unique"):
        Order(
            order_id="ORD-1",
            customer_id="CUST-1",
            status="placed",
            region="CN",
            items=(order_item, order_item),
            purchased_at=instant,
        )


def test_inventory_rejects_negative_stock(instant: datetime) -> None:
    with pytest.raises(ValidationError):
        Inventory(product_id="HEADPHONES-1", available_quantity=-1, checked_at=instant)


def test_estimate_rejects_reversed_dates(delivery_estimate: DeliveryEstimate) -> None:
    with pytest.raises(ValidationError):
        DeliveryEstimate.model_validate(
            {**delivery_estimate.model_dump(), "latest_date": "2026-12-01"}
        )


def test_citation_preserves_source_and_rejects_reversed_effective_dates(
    citation: PolicyCitation,
) -> None:
    assert PolicyCitation.model_validate_json(citation.model_dump_json()) == citation
    with pytest.raises(ValidationError):
        PolicyCitation.model_validate({**citation.model_dump(), "effective_to": "2025-01-01"})


def test_citation_preserves_verbatim_evidence(citation: PolicyCitation) -> None:
    verbatim = "\n  Replacement evidence with original formatting.  \n"
    result = PolicyCitation.model_validate({**citation.model_dump(), "text": verbatim})
    assert result.text == verbatim
    with pytest.raises(ValidationError):
        PolicyCitation.model_validate({**citation.model_dump(), "text": " \n "})


def test_json_tool_envelope_preserves_nested_verbatim_payloads() -> None:
    payload = {"citations": [{"text": "\n  Verbatim policy evidence.  \n"}]}
    result = ToolResult[JsonValue].success(payload)
    restored = ToolResult[JsonValue].model_validate_json(result.model_dump_json())
    assert restored.data == payload


@pytest.mark.parametrize(
    "changes",
    [
        {"expires_at": "2026-12-07T10:00:00Z"},
        {"policy_citations": []},
        {"product_id": "OTHER-PRODUCT"},
        {"quantity": 0},
    ],
)
def test_proposals_require_evidence_valid_lifetime_and_matching_product(
    changes: dict[str, object], proposal: PendingProposal
) -> None:
    with pytest.raises(ValidationError):
        PendingProposal.model_validate({**proposal.model_dump(), **changes})


@pytest.mark.parametrize("consumed_offset", [-1, 15, 16])
def test_confirmation_rejects_consumption_outside_its_lifetime(
    consumed_offset: int, instant: datetime
) -> None:
    with pytest.raises(ValidationError):
        Confirmation(
            confirmation_id="CONF-1",
            proposal_id="PROP-1",
            customer_id="CUST-1",
            confirmed_at=instant,
            expires_at=instant + timedelta(minutes=15),
            consumed_at=instant + timedelta(minutes=consumed_offset),
        )


def test_confirmation_compares_instants_across_daylight_saving_fold() -> None:
    timezone = ZoneInfo("America/New_York")
    confirmation = Confirmation(
        confirmation_id="CONF-1",
        proposal_id="PROP-1",
        customer_id="CUST-1",
        confirmed_at=datetime(2026, 11, 1, 1, 50, tzinfo=timezone, fold=0),
        expires_at=datetime(2026, 11, 1, 1, 10, tzinfo=timezone, fold=1),
        consumed_at=datetime(2026, 11, 1, 1, 5, tzinfo=timezone, fold=1),
    )
    assert confirmation.confirmed_at.tzinfo is UTC
    assert confirmation.expires_at - confirmation.confirmed_at == timedelta(minutes=20)


def test_session_rejects_other_customers_proposal(proposal: PendingProposal) -> None:
    with pytest.raises(ValidationError, match="session customer"):
        SessionState(session_id="SESSION-1", customer_id="CUST-OTHER", pending_proposal=proposal)


def test_session_response_preserves_nested_evidence_and_trace(proposal: PendingProposal) -> None:
    response = SessionResponse(
        answer="Replacement available; please confirm. [defects-v1-section2]",
        citations=proposal.policy_citations,
        pending_proposal=proposal,
        tool_trace=(
            ToolTrace(
                tool_name="get_return_policy",
                arguments={"order_id": "ORD-1", "item_id": "ITEM-1"},
                observation=ToolResult.success({"status": "found"}),
                duration_ms=1.0,
            ),
        ),
    )
    assert SessionResponse.model_validate_json(response.model_dump_json()) == response


def test_replacement_contract_cannot_claim_real_execution(proposal: PendingProposal) -> None:
    with pytest.raises(ValidationError):
        Replacement(
            replacement_id="REPL-1",
            proposal_id=proposal.proposal_id,
            confirmation_id="CONF-1",
            idempotency_key="demo-operation-1",
            customer_id=proposal.customer_id,
            order_id=proposal.order_id,
            item_id=proposal.item_id,
            product_id=proposal.product_id,
            quantity=1,
            simulated=False,
            created_at=proposal.created_at,
            delivery_estimate=proposal.delivery_estimate,
        )
