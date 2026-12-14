from decimal import Decimal

import pytest

from reflection_agent.core.schemas import OrderResult, Request, SupportResult
from reflection_agent.integrations.mock_support import check_support_options, get_order
from reflection_agent.workflow.router import choose_route


def route(request):
    order = (
        OrderResult.model_validate(get_order.invoke({"order_id": request.order_id}))
        if request.order_id
        else None
    )
    support = (
        SupportResult.model_validate(check_support_options.invoke({"order_id": request.order_id}))
        if order and order.found
        else None
    )
    return choose_route(request, order, support)


@pytest.mark.parametrize(
    ("intent", "order_id", "expected"),
    [
        ("tracking", "ORD1001", "direct"),
        ("return", "ORD1003", "rules"),
        ("warranty", "ORD1002", "rules"),
        ("recommendation", "ORD1002", "reflect"),
        ("return", None, "clarify"),
        ("tracking", "absent", "clarify"),
        ("delivery_dispute", "ORD1002", "human_review"),
        ("recommendation", "ORD1001", "clarify"),
    ],
)
def test_routes(intent, order_id, expected):
    assert route(Request(intent=intent, order_id=order_id)).route == expected


def test_multiple_options_do_not_force_reflection():
    decision = route(Request(intent="warranty", order_id="ORD1002"))
    assert decision.route == "rules"
    assert decision.answer is not None
    assert "warranty assessment" in decision.answer.lower()
    assert "protection assessment" in decision.answer.lower()


def test_authority_precedes_missing_facts():
    assert route(Request(intent="return", exception_requested=True)).route == "human_review"
    assert (
        route(
            Request(intent="return", refund_requested=True, requested_refund=Decimal("500.01"))
        ).route
        == "human_review"
    )


def test_refund_amount_is_not_assumed_from_order_price():
    decision = route(Request(intent="return", order_id="ORD1004", refund_requested=True))
    assert decision.route == "clarify"
    assert "amount" in decision.reason
    assert (
        route(
            Request(
                intent="return",
                order_id="ORD1004",
                refund_requested=True,
                requested_refund=Decimal("500"),
            )
        ).route
        == "rules"
    )


def test_unknown_option_requires_details_not_denial():
    decision = route(Request(intent="warranty", order_id="ORD1003"))
    assert decision.route == "clarify"
    assert "recorded mechanical failure" in decision.reason


def test_amount_above_authority_is_not_hidden_by_a_false_flag():
    assert route(Request(intent="return", requested_refund=Decimal("501"))).route == "human_review"
