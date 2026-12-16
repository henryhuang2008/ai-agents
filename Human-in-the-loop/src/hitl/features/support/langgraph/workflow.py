from contextlib import contextmanager
from typing import Any, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from hitl.features.approvals.service import ApprovalService, ProposalMismatch
from hitl.features.support.langchain.agent import SupportAgent
from hitl.features.support.tools.orders import lookup_order
from hitl.shared.persistence.database import sqlite_path


class SupportState(TypedDict, total=False):
    request: str
    order_id: str
    lookup_proposal: dict[str, Any]
    lookup_result: dict[str, Any]
    reply: str
    rejected: bool
    outcome: dict[str, Any]


class SimulatedDelivery:
    """Deterministic delivery simulator; it never contacts a real messaging service."""

    def __init__(self, approvals: ApprovalService | None = None) -> None:
        self.approvals = approvals
        self.deliveries: list[dict[str, Any]] = []

    def send(self, workflow_id: str, reply: str, action_id: str | None = None) -> dict[str, Any]:
        if self.approvals is not None and action_id is not None:
            durable = self.approvals.record_simulated_delivery(
                action_id,
                workflow_id,
                {"workflow_id": workflow_id, "status": "simulated", "reply": reply},
            )
            result = durable["payload"]
            if result not in self.deliveries:
                self.deliveries.append(result)
            return result
        if any(item["workflow_id"] == workflow_id for item in self.deliveries):
            return next(item for item in self.deliveries if item["workflow_id"] == workflow_id)
        result = {
            "workflow_id": workflow_id,
            "status": "simulated",
            "reply": reply,
        }
        self.deliveries.append(result)
        return result


class SupportWorkflow:
    def __init__(
        self,
        approval_service: ApprovalService,
        checkpoint_database_url: str,
        agent: SupportAgent,
        delivery: SimulatedDelivery | None = None,
    ) -> None:
        self.approvals = approval_service
        self.checkpoint_database_url = checkpoint_database_url
        self.agent = agent
        self.delivery = delivery or SimulatedDelivery()

    def start(self, request: str, order_id: str, workflow_id: str | None = None) -> dict[str, Any]:
        workflow = self.approvals.create_workflow(
            {"message": request, "order_id": order_id},
            "support_framework",
            workflow_id,
        )
        self.approvals.set_workflow_status(workflow["id"], "running", "receive_request")
        return self._invoke(
            {"request": request, "order_id": order_id},
            workflow["id"],
        )

    def resume(self, workflow_id: str) -> dict[str, Any]:
        workflow = self.approvals.get_workflow(workflow_id)
        approvals = [
            item
            for item in self.approvals.list_approvals()
            if item["workflow_id"] == workflow_id and item["status"] in {"approved", "rejected"}
        ]
        if not approvals:
            return {"workflow": workflow, "waiting": True, "interrupts": []}
        latest = max(approvals, key=lambda item: item["created_at"])
        return self._invoke(
            Command(resume={"approval_id": latest["id"], "decision": latest["status"]}),
            workflow_id,
        )

    def _invoke(self, input_value: Any, workflow_id: str) -> dict[str, Any]:
        try:
            with self._checkpointer() as checkpointer:
                graph = self._build_graph(checkpointer, workflow_id)
                config = {"configurable": {"thread_id": workflow_id}}
                updates = list(
                    graph.stream(
                        input_value,
                        config,
                        stream_mode="updates",
                    )
                )
                interrupts = tuple(
                    item for update in updates for item in update.get("__interrupt__", ())
                )
                if interrupts:
                    return {
                        "workflow": self.approvals.get_workflow(workflow_id),
                        "waiting": True,
                        "interrupts": [item.value for item in interrupts],
                    }
                result = graph.get_state(config).values
        except Exception as error:
            self.approvals.set_workflow_status(
                workflow_id,
                "failed",
                "workflow",
                {"error": str(error)},
            )
            raise
        return {
            "workflow": self.approvals.get_workflow(workflow_id),
            "waiting": False,
            "result": result,
        }

    @contextmanager
    def _checkpointer(self):
        with SqliteSaver.from_conn_string(sqlite_path(self.checkpoint_database_url)) as saver:
            yield saver

    def _build_graph(self, checkpointer: Any, workflow_id: str):
        builder = StateGraph(SupportState)

        def propose_lookup(state: SupportState) -> SupportState:
            proposal = self.agent.propose_lookup(state["request"])
            return {"lookup_proposal": proposal}

        def lookup_review(state: SupportState) -> SupportState:
            proposal = state["lookup_proposal"]
            payload = {
                "tool": proposal["tool"],
                "arguments": proposal["arguments"],
                "reason": "Read the requested order status before drafting a reply.",
            }
            approval = self._approval(workflow_id, "tool_lookup", payload, "lookup")
            decision = interrupt(
                {
                    "approval_id": approval["id"],
                    "checkpoint": "tool_lookup",
                    "action": payload,
                }
            )
            current = self.approvals.get_approval(approval["id"])
            if current["status"] == "rejected" or decision.get("decision") == "rejected":
                self.approvals.set_workflow_status(
                    workflow_id,
                    "rejected",
                    "tool_lookup",
                    {"reason": "Order lookup rejected"},
                )
                return {"rejected": True}
            return {}

        def run_lookup(state: SupportState) -> SupportState:
            proposal = state["lookup_proposal"]
            approval = self._find_approval(workflow_id, "tool_lookup")
            continuation = self.approvals.claim_continuation(
                approval["id"],
                approval["proposal_version"],
                {
                    "tool": "lookup_order",
                    "arguments": proposal["arguments"],
                    "reason": "Read the requested order status before drafting a reply.",
                },
            )
            if continuation["status"] == "completed":
                return {"lookup_result": continuation["result"]}
            if continuation["status"] == "running" and not continuation.get("claimed"):
                raise RuntimeError("Order lookup continuation is already running")
            try:
                order = lookup_order(**proposal["arguments"]).model_dump()
            except Exception as error:
                self.approvals.finish_continuation(continuation["id"], error=str(error))
                self.approvals.set_workflow_status(
                    workflow_id, "failed", "tool_lookup", {"error": str(error)}
                )
                raise
            self.approvals.finish_continuation(continuation["id"], result=order)
            return {"lookup_result": order}

        def draft(state: SupportState) -> SupportState:
            return {
                "reply": self.agent.draft_reply(
                    state["request"],
                    state["lookup_result"],
                )
            }

        def response_review(state: SupportState) -> SupportState:
            payload = {
                "reply": state["reply"],
                "reason": "Approve the exact customer reply before simulated delivery.",
            }
            approval = self._approval(workflow_id, "response_review", payload, "response")
            decision = interrupt(
                {
                    "approval_id": approval["id"],
                    "checkpoint": "response_review",
                    "action": payload,
                }
            )
            current = self.approvals.get_approval(approval["id"])
            if current["status"] == "rejected" or decision.get("decision") == "rejected":
                self.approvals.set_workflow_status(
                    workflow_id,
                    "rejected",
                    "response_review",
                    {"reason": "Customer reply rejected"},
                )
                return {"rejected": True}
            continuation = self.approvals.claim_continuation(
                approval["id"],
                approval["proposal_version"],
                payload,
            )
            return {"response_continuation_id": continuation["id"]}

        def deliver(state: SupportState) -> SupportState:
            approval = self._find_approval(workflow_id, "response_review")
            continuation = self.approvals.get_continuation_for_approval(approval["id"])
            if continuation["status"] == "completed":
                result = continuation["result"]
                return {"outcome": result}
            result = self.delivery.send(workflow_id, state["reply"], continuation["id"])
            self.approvals.finish_continuation(continuation["id"], result=result)
            self.approvals.set_workflow_status(
                workflow_id,
                "completed",
                "finish",
                result,
            )
            return {"outcome": result}

        def route_after_lookup(state: SupportState) -> str:
            return END if state.get("rejected") else "run_lookup"

        def route_after_response(state: SupportState) -> str:
            return END if state.get("rejected") else "deliver"

        builder.add_node("propose_lookup", propose_lookup)
        builder.add_node("lookup_review", lookup_review)
        builder.add_node("run_lookup", run_lookup)
        builder.add_node("draft", draft)
        builder.add_node("response_review", response_review)
        builder.add_node("deliver", deliver)
        builder.add_edge(START, "propose_lookup")
        builder.add_edge("propose_lookup", "lookup_review")
        builder.add_conditional_edges("lookup_review", route_after_lookup)
        builder.add_edge("run_lookup", "draft")
        builder.add_edge("draft", "response_review")
        builder.add_conditional_edges("response_review", route_after_response)
        builder.add_edge("deliver", END)
        return builder.compile(checkpointer=checkpointer)

    def _approval(
        self,
        workflow_id: str,
        checkpoint: str,
        payload: dict[str, Any],
        resume_stage: str,
    ) -> dict[str, Any]:
        return self.approvals.create_approval(
            workflow_id,
            checkpoint,
            "v1",
            "support_action",
            payload,
            {"thread_id": workflow_id, "resume_stage": resume_stage},
        )

    def _find_approval(self, workflow_id: str, checkpoint: str) -> dict[str, Any]:
        matches = [
            item
            for item in self.approvals.list_approvals()
            if item["workflow_id"] == workflow_id and item["checkpoint"] == checkpoint
        ]
        if not matches:
            raise ProposalMismatch(f"Missing approval for {checkpoint}")
        return max(matches, key=lambda item: item["created_at"])
