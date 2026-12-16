from typing import Any


def middleware_request_to_action(interrupt_value: dict[str, Any]) -> dict[str, Any]:
    """Normalize a LangChain HITL request into the shared action shape."""

    action_requests = interrupt_value.get("action_requests", [])
    if len(action_requests) != 1:
        raise ValueError("The support demonstration requires exactly one tool action request")
    request = action_requests[0]
    return {
        "tool": request["name"],
        "arguments": request.get("args", {}),
        "reason": interrupt_value.get("review_configs", {}).get(
            request["name"],
            "Tool execution requires approval.",
        ),
    }


def decision_to_middleware_resume(approval: dict[str, Any]) -> dict[str, Any]:
    """Translate a shared approval decision into a LangChain HITL response."""

    if approval["status"] == "approved":
        return {"decisions": [{"type": "approve"}]}
    if approval["status"] == "rejected":
        return {"decisions": [{"type": "reject", "message": approval.get("decision_note")}]}
    raise ValueError("Only decided approvals can be resumed")

