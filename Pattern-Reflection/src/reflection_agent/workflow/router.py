"""One router: authority first, then missing facts, rules and selective reflection."""

from reflection_agent.core.schemas import (
    Decision,
    Draft,
    Issue,
    OptionKind,
    OrderResult,
    Request,
    SupportResult,
)
from reflection_agent.integrations.mock_support import DETAIL_LABELS, REFUND_LIMIT

LABELS = {
    "return_request": "return request",
    "warranty_assessment": "warranty assessment",
    "protection_assessment": "protection assessment",
}


def available_options(support: SupportResult | None) -> list[OptionKind]:
    return [] if support is None else [o.kind for o in support.options if o.eligible is True]


def choose_route(
    request: Request,
    order_result: OrderResult | None,
    support: SupportResult | None,
) -> Decision:
    if request.exception_requested:
        return Decision(route="human_review", reason="A policy exception needs human approval.")
    limit = REFUND_LIMIT if support is None else support.refund_limit
    if request.requested_refund is not None:
        if request.requested_refund > limit:
            return Decision(route="human_review", reason=f"Refund exceeds the USD {limit} limit.")
    if request.intent == "delivery_dispute":
        return Decision(route="human_review", reason="A delivery dispute requires investigation.")
    if request.intent == "unknown":
        return Decision(
            route="clarify", reason="Do you need tracking, a return, or support options?"
        )
    if request.order_id is None:
        return Decision(route="clarify", reason="What is your order ID?")
    if order_result is None or not order_result.found or order_result.order is None:
        return Decision(route="clarify", reason="Order not found. Please check the order ID.")
    order = order_result.order
    if (
        request.intent != "tracking"
        and request.reported_problem != "unknown"
        and order.damage_type is not None
        and request.reported_problem != order.damage_type
    ):
        return Decision(
            route="human_review",
            reason="The reported damage conflicts with the order record; investigate first.",
        )
    if request.intent == "tracking":
        return Decision(
            route="direct",
            reason="Recorded tracking directly answers this question.",
            answer=f"Order {order.order_id} is {order.tracking.replace('_', ' ')}.",
        )
    if support is None or not support.found:
        return Decision(
            route="clarify", reason="Support facts are unavailable; check the order ID."
        )
    if request.refund_requested and request.requested_refund is None:
        return Decision(route="clarify", reason="What refund amount are you requesting in USD?")
    targets: dict[str, OptionKind] = {
        "return": "return_request",
        "warranty": "warranty_assessment",
        "protection": "protection_assessment",
    }
    relevant = [
        o
        for o in support.options
        if request.intent == "recommendation" or o.kind == targets.get(request.intent)
    ]
    if not relevant:
        return Decision(route="clarify", reason="Which support option would you like checked?")
    missing = sorted({name for o in relevant if o.eligible is None for name in o.missing_fields})
    if missing or any(o.eligible is None for o in relevant):
        return Decision(
            route="clarify",
            reason="Please confirm: "
            + (
                ", ".join(DETAIL_LABELS.get(name, name) for name in missing)
                or "the missing recorded support details"
            )
            + ".",
        )
    available = available_options(support)
    if request.intent == "recommendation" and len(available) > 1:
        return Decision(
            route="reflect", reason="A recommendation must compare valid support options."
        )
    statements = [f"{LABELS[o.kind].capitalize()}: {o.reason}" for o in relevant]
    if available:
        statements.append("Available next steps: " + ", ".join(LABELS[o] for o in available) + ".")
    statements.append(
        "These are request/assessment options, not an approved refund or service date."
    )
    return Decision(
        route="rules",
        reason="Explicit tool rules resolve the eligibility question.",
        answer=" ".join(statements),
    )


def simple_draft(decision: Decision, support: SupportResult | None) -> Draft:
    options = available_options(support)
    return Draft(
        answer=decision.answer or "",
        covered_options=options,
        next_step="tracking"
        if decision.route == "direct"
        else options[0]
        if len(options) == 1
        else "explain_options",
    )


def validate_draft(draft: Draft, support: SupportResult | None, *, tracking: bool) -> list[Issue]:
    """Check structured claims; semantic prose is checked separately by DeepSeek."""
    allowed = set(available_options(support))
    issues = []
    if set(draft.covered_options) != allowed or len(draft.covered_options) != len(allowed):
        issues.append(
            Issue(
                problem="The listed support options differ from tool results.",
                required_change="Set covered_options to exactly "
                + str(sorted(allowed))
                + "; include only eligible=true options, even if other options are discussed.",
            )
        )
    next_steps = {"tracking"} if tracking else {"explain_options", *allowed}
    if draft.next_step not in next_steps:
        issues.append(
            Issue(
                problem="The next step is not supported by tool results.",
                required_change="Choose an available request/assessment or explain options.",
            )
        )
    return issues
