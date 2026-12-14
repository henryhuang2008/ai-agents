import json
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import ValidationError

from app.agent.control import (
    escalate,
    execute_simulation,
    locked_run,
    proposal,
    save_report,
    verify_simulation,
)
from app.agent.executor import ToolExecutor, tool_schemas
from app.agent.prompts import REPORT, SYSTEM
from app.agent.state import AgentReport, AgentState
from app.agent.store import RunStore
from app.llm.errors import GatewayError
from app.llm.registry import ModelProfile
from db.models import Approval


def build_graph(store: RunStore, profile: ModelProfile, transport: Any, checkpointer: Any) -> Any:
    executor = ToolExecutor(store)
    scope = store.scope

    def gather(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
        store.guard()
        arguments = {
            "service": scope.service,
            "environment": scope.environment,
            "time_range": scope.time_range.model_dump(mode="json"),
        }
        calls = [
            (name, dict(arguments))
            for name in ("list_deployments", "search_logs", "get_service_health")
        ]
        calls.append(("search_runbooks", {"service": scope.service, "query": "database"}))
        requests = [
            {"id": f"baseline-{i}", "name": name, "args": args, "type": "tool_call"}
            for i, (name, args) in enumerate(calls)
        ]
        messages: list[Any] = [AIMessage(content="", tool_calls=requests)]
        for i, (name, args) in enumerate(calls):
            result = executor.run(name, args, f"baseline/{name}", config)
            messages.append(
                ToolMessage(content=json.dumps(result), tool_call_id=f"baseline-{i}", name=name)
            )
        return {"messages": messages, "tool_count": len(calls)}

    def assess(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
        store.guard()
        store.event(
            f"assess/{state['steps']}/started",
            "analysis.started",
            "Comparing the retrieved signals and checking evidence gaps.",
        )
        response = store.model(
            profile,
            transport,
            f"assess/{state['steps']}",
            list(state["messages"]),
            config,
            tools=tool_schemas(),
        )
        return {"messages": [response], "steps": state["steps"] + 1}

    def tools(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
        store.guard()
        last = state["messages"][-1]
        assert isinstance(last, AIMessage)
        messages = []
        count = state["tool_count"]
        for index, call in enumerate(last.tool_calls):
            if count >= scope.max_tools:
                result: dict[str, Any] = {
                    "error": "Tool budget exhausted. Produce an evidence-limited report."
                }
            else:
                result = executor.run(
                    call["name"], call["args"], f"round/{state['steps']}/{index}", config
                )
                count += 1
            messages.append(
                ToolMessage(content=json.dumps(result), tool_call_id=call["id"], name=call["name"])
            )
        return {"messages": messages, "tool_count": count}

    def route(state: AgentState) -> str:
        last = state["messages"][-1]
        return "tools" if isinstance(last, AIMessage) and last.tool_calls else "report"

    def after_tools(state: AgentState) -> str:
        return (
            "report"
            if state["steps"] >= scope.max_steps - 1 or state["tool_count"] >= scope.max_tools
            else "assess"
        )

    def report(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
        store.guard()
        store.event("report/started", "report.started", "Preparing an evidence-backed report.")
        evidence = store.evidence()
        messages = list(state["messages"]) + [
            HumanMessage(
                content=REPORT
                + json.dumps(AgentReport.model_json_schema())
                + "\nAllowed exact evidence references (copy these verbatim):\n"
                + json.dumps(list(evidence))
            )
        ]
        response = store.model(
            profile, transport, f"report/{state['steps']}", messages, config, json_output=True
        )
        try:
            document = AgentReport.model_validate_json(str(response.content))
        except ValidationError:
            raise GatewayError(
                "invalid_report",
                "Invalid incident report. No action was executed; try again.",
            ) from None
        references = {ref for finding in document.findings for ref in finding.evidence_refs}
        references.update(document.recommendation.evidence_refs)
        if not references or not references.issubset(evidence):
            raise GatewayError(
                "invalid_citations",
                "Unretrieved evidence was cited. No action was executed; try again.",
            )
        cited_types = {evidence[ref].source_type for ref in references}
        if document.outcome == "diagnosed" and not cited_types.intersection(
            {"deployment", "log", "metric"}
        ):
            raise GatewayError(
                "unsupported_diagnosis",
                "There is not enough operational evidence to support this diagnosis.",
            )
        if document.outcome == "insufficient_evidence" and (
            document.confidence != "low" or document.recommendation.action != "escalate"
        ):
            raise GatewayError(
                "invalid_uncertainty",
                "An evidence-limited report must express uncertainty and recommend escalation.",
            )
        if document.recommendation.action == "propose_rollback":
            action_types = {
                evidence[ref].source_type for ref in document.recommendation.evidence_refs
            }
            if "deployment" not in action_types or not action_types.intersection({"log", "metric"}):
                raise GatewayError(
                    "unsupported_action",
                    "A rollback proposal requires deployment and operational evidence.",
                )
        return {"report": document.model_dump(mode="json"), "steps": state["steps"] + 1}

    def publish(state: AgentState) -> dict[str, Any]:
        save_report(store, AgentReport.model_validate(state["report"]))
        return {}

    def control(state: AgentState) -> dict[str, Any]:
        store.guard()
        document = AgentReport.model_validate(state["report"])
        if document.recommendation.action == "propose_rollback":
            approval = proposal(store, document)
            # Always interrupt on initial execution, including when an API decision races
            # checkpoint persistence. The resume value is never treated as authorization.
            interrupt({"approval_id": str(approval.id), "proposal_hash": approval.proposal_hash})
            with store.factory.begin() as db:
                row = locked_run(db, scope.run_id)
                saved = db.get(Approval, approval.id)
                if saved is None or saved.proposal_hash != approval.proposal_hash:
                    raise GatewayError("stale_approval", "The current proposal changed.")
                if saved.status == "rejected":
                    escalate(
                        db,
                        row,
                        "The rollback proposal was rejected. "
                        + (saved.decision_note or "Review the incident with the service owner."),
                        saved.evidence_refs,
                    )
                    return {"finish_status": "escalated"}
                if saved.status != "approved":
                    raise GatewayError("approval_required", "A current approval is required.")
            return {"approval_id": str(approval.id)}
        if document.recommendation.action == "escalate":
            with store.factory.begin() as db:
                row = locked_run(db, scope.run_id)
                escalate(
                    db,
                    row,
                    document.recommendation.description,
                    document.recommendation.evidence_refs
                    or [ref for finding in document.findings for ref in finding.evidence_refs],
                )
            return {"finish_status": "escalated"}
        return {"finish_status": "completed"}

    def action(state: AgentState) -> dict[str, Any]:
        execute_simulation(store, state["approval_id"])
        return {}

    def verify(state: AgentState) -> dict[str, Any]:
        verify_simulation(store, state["approval_id"])
        return {"finish_status": "completed"}

    builder = StateGraph(AgentState)
    builder.add_node("gather_evidence", gather)
    builder.add_node("assess", assess)
    builder.add_node("tools", tools)
    builder.add_node("report", report)
    builder.add_node("publish_report", publish)
    builder.add_node("human_control", control)
    builder.add_node("simulate_recovery", action)
    builder.add_node("verify_recovery", verify)
    builder.add_edge(START, "gather_evidence")
    builder.add_edge("gather_evidence", "assess")
    builder.add_conditional_edges("assess", route, {"tools": "tools", "report": "report"})
    builder.add_conditional_edges("tools", after_tools, {"assess": "assess", "report": "report"})
    builder.add_edge("report", "publish_report")
    builder.add_edge("publish_report", "human_control")
    builder.add_conditional_edges(
        "human_control",
        lambda state: "action" if state.get("approval_id") else "end",
        {"action": "simulate_recovery", "end": END},
    )
    builder.add_edge("simulate_recovery", "verify_recovery")
    builder.add_edge("verify_recovery", END)
    return builder.compile(checkpointer=checkpointer, name="incident-investigation")


def initial_state(prompt: str, store: RunStore) -> AgentState:
    scope = store.scope
    description = (
        f"Fixed scope: service={scope.service}; environment={scope.environment}; "
        f"window={scope.time_range.model_dump_json()}."
    )
    return AgentState(
        messages=[SystemMessage(content=SYSTEM + "\n" + description), HumanMessage(content=prompt)],
        steps=0,
        tool_count=0,
        report=None,
    )
