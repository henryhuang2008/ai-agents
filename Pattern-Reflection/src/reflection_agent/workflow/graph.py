"""One LangGraph: understand, tools, route, optional bounded reflection, finish."""

# Graph edges establish optional keys before their consuming node runs.
# pyright: reportTypedDictNotRequiredAccess=false

import json
from typing import Any, TypedDict

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from reflection_agent.core.config import Settings
from reflection_agent.core.schemas import (
    Decision,
    Draft,
    Issue,
    OrderResult,
    Request,
    Result,
    Review,
    SupportResult,
)
from reflection_agent.integrations.deepseek import DeepSeek, Model
from reflection_agent.integrations.mock_support import check_support_options, get_order
from reflection_agent.workflow.router import choose_route, simple_draft, validate_draft


class Input(TypedDict):
    user_message: str


class Output(TypedDict):
    result: Result


class State(Input, total=False):
    request: Request
    order: OrderResult
    support: SupportResult
    snapshot: str
    decision: Decision
    draft: Draft
    review: Review | None
    issues: list[Issue]
    reviewed_json: str | None
    revisions: int
    reviews: int
    tool_calls: list[str]
    error: str
    result: Result


def run_agent(
    message: str, settings: Settings | None = None, *, model: Model | None = None
) -> Result:
    """Run one independent question. Model injection is for tests; the app uses DeepSeek."""
    if not message.strip():
        return Result(
            status="clarification_needed", route="clarify", reason="What can I help with?"
        )
    try:
        settings = settings or Settings.from_env()
    except ValueError:
        return Result(status="technical_failure", reason="Invalid environment configuration.")
    llm = model if model is not None else DeepSeek(settings)

    def understand(state: State) -> dict[str, Any]:
        initial = {"revisions": 0, "reviews": 0, "tool_calls": []}
        try:
            request = llm.understand(state["user_message"])
            return {**initial, "request": Request.model_validate(request.model_dump(), strict=True)}
        except Exception:
            return {
                **initial,
                "error": "Request understanding failed; check DeepSeek configuration/output.",
            }

    def collect(state: State) -> dict[str, Any]:
        request = state["request"]
        updates: dict[str, Any] = {"tool_calls": []}
        try:
            if request.order_id is not None and request.intent != "unknown":
                updates["tool_calls"].append("get_order")
                order = OrderResult.model_validate(get_order.invoke({"order_id": request.order_id}))
                updates["order"] = order
                if order.order is not None:
                    if order.order.order_id != request.order_id.strip().upper():
                        raise ValueError("Tool returned a different order")
                    if request.intent not in ("tracking", "delivery_dispute"):
                        updates["tool_calls"].append("check_support_options")
                        support = SupportResult.model_validate(
                            check_support_options.invoke(
                                {
                                    "order_id": request.order_id,
                                    "reported_problem": request.reported_problem,
                                }
                            )
                        )
                        if not support.found or support.order_id != order.order.order_id:
                            raise ValueError("Inconsistent tool results")
                        updates["support"] = support
            updates["snapshot"] = json.dumps(
                {
                    "user_message": state["user_message"],
                    "customer_claims": request.model_dump(mode="json"),
                    "order": updates["order"].model_dump(mode="json")
                    if "order" in updates
                    else None,
                    "support": (
                        updates["support"].model_dump(mode="json") if "support" in updates else None
                    ),
                    "authority": "Read-only USD demo. Options permit requests/assessments only. "
                    "No refund approvals, actions, service times or guarantees.",
                },
                sort_keys=True,
            )
        except Exception:
            updates["error"] = "Mock business tool failed or returned inconsistent data."
        return updates

    def route(state: State) -> dict[str, Any]:
        return {
            "decision": choose_route(state["request"], state.get("order"), state.get("support"))
        }

    def make_draft(state: State) -> dict[str, Any]:
        try:
            draft = (
                simple_draft(state["decision"], state.get("support"))
                if state["decision"].route in ("direct", "rules")
                else llm.draft(state["snapshot"])
            )
            return {"draft": Draft.model_validate(draft.model_dump(), strict=True)}
        except Exception:
            return {"error": "Answer drafting failed; no partial answer is available."}

    def validate(state: State) -> dict[str, Any]:
        issues = validate_draft(
            state["draft"], state.get("support"), tracking=state["request"].intent == "tracking"
        )
        decision = state["decision"]
        if decision.route in ("direct", "rules"):
            expected = simple_draft(decision, state.get("support"))
            if issues or state["draft"] != expected:
                decision = Decision(
                    route="reflect", reason="The simple answer needs content review."
                )
        return {"issues": issues, "decision": decision}

    def review(state: State) -> dict[str, Any]:
        updates: dict[str, Any] = {"reviews": state["reviews"] + 1}
        try:
            reviewed_json = state["draft"].model_dump_json()
            assessment = llm.review(state["snapshot"], state["draft"].model_copy(deep=True))
            assessment = Review.model_validate(assessment.model_dump(), strict=True)
            issues = state["issues"] + assessment.issues
            updates.update(
                review=Review(passed=not issues, issues=issues), reviewed_json=reviewed_json
            )
        except Exception:
            updates["error"] = "Answer review failed; no partial answer is available."
        return updates

    def revise(state: State) -> dict[str, Any]:
        assessment = state.get("review")
        if assessment is None or assessment.passed:
            return {"error": "Revision requires a failed review."}
        updates: dict[str, Any] = {
            "revisions": state["revisions"] + 1,
            "review": None,
            "reviewed_json": None,
        }
        try:
            draft = llm.revise(
                state["snapshot"],
                state["draft"].model_copy(deep=True),
                assessment.model_copy(deep=True),
            )
            updates["draft"] = Draft.model_validate(draft.model_dump(), strict=True)
        except Exception:
            updates["error"] = "Answer revision failed; no partial answer is available."
        return updates

    def finish(state: State) -> dict[str, Any]:
        decision = state.get("decision")
        common = {
            "route": decision.route if decision else None,
            "revisions": state["revisions"],
            "reviews": state["reviews"],
            "tool_calls": state["tool_calls"],
        }
        if state.get("error"):
            result = Result(status="technical_failure", reason=state["error"], **common)
        elif decision is None:
            result = Result(
                status="technical_failure", reason="No routing decision was made.", **common
            )
        elif decision.route in ("clarify", "human_review"):
            status = "clarification_needed" if decision.route == "clarify" else "human_review"
            result = Result(status=status, reason=decision.reason, **common)
        else:
            draft = state["draft"]
            valid = not validate_draft(
                draft, state.get("support"), tracking=state["request"].intent == "tracking"
            )
            if decision.route == "reflect":
                assessment = state.get("review")
                valid = (
                    valid
                    and assessment is not None
                    and assessment.passed
                    and state.get("reviewed_json") == draft.model_dump_json()
                )
            if valid:
                result = Result(
                    status="answered", reason=decision.reason, answer=draft.answer, **common
                )
            else:
                common["route"] = "human_review"
                result = Result(
                    status="human_review",
                    reason="Review did not pass within the revision "
                    "budget; a person must assess this request.",
                    **common,
                )
        return {"result": result}

    def after_review(state: State) -> str:
        if state.get("error") or state["review"] is None or state["review"].passed:
            return "finish"
        return "revise" if state["revisions"] < settings.max_revisions else "finish"

    graph = StateGraph(State, input_schema=Input, output_schema=Output)
    for name, node in (
        ("understand", understand),
        ("collect", collect),
        ("route", route),
        ("draft", make_draft),
        ("validate", validate),
        ("review", review),
        ("revise", revise),
        ("finish", finish),
    ):
        graph.add_node(name, node)
    graph.add_edge(START, "understand")
    graph.add_conditional_edges("understand", lambda s: "finish" if s.get("error") else "collect")
    graph.add_conditional_edges("collect", lambda s: "finish" if s.get("error") else "route")
    graph.add_conditional_edges(
        "route",
        lambda s: "finish" if s["decision"].route in ("clarify", "human_review") else "draft",
    )
    graph.add_conditional_edges("draft", lambda s: "finish" if s.get("error") else "validate")
    graph.add_conditional_edges(
        "validate", lambda s: "review" if s["decision"].route == "reflect" else "finish"
    )
    graph.add_conditional_edges("review", after_review)
    graph.add_conditional_edges("revise", lambda s: "finish" if s.get("error") else "validate")
    graph.add_edge("finish", END)
    try:
        output = graph.compile().invoke({"user_message": message}, {"recursion_limit": 32})
        return Result.model_validate(output["result"])
    except GraphRecursionError:
        return Result(status="technical_failure", reason="Workflow step limit reached.")
