"""Test fixture for in-memory investigation runs."""

from dataclasses import dataclass
import json

from langchain_core.messages import HumanMessage, SystemMessage

from context_engineering.bootstrap import Foundation, prepare_foundation
from context_engineering.config import Settings
from context_engineering.contracts import InvestigationInput
from context_engineering.graph.builder import build_investigation_graph
from context_engineering.graph.state import ConversationSummary
from context_engineering.history.models import HistoryEvent
from context_engineering.llm.contracts import ChatAdapter


@dataclass
class InvestigationRuntime:
    foundation: Foundation
    adapter: ChatAdapter

    def run(self, request: InvestigationInput, diagnostics, *, constraints: list[str] | None = None):
        if request.mode != "start":
            raise NotImplementedError("the in-memory test runtime cannot resume a task")
        prompt = self.foundation.prompts["incident_agent"]
        task_constraints = constraints if constraints is not None else [
            "Read-only diagnostics; do not restart or mutate the service",
        ]
        state = {
            "identity": request.identity, "run_id": request.run_id, "status": "running",
            "goal": request.request, "constraints": task_constraints,
            "hypotheses": [], "findings": [], "completed_steps": [],
            "pending_steps": ["diagnostics", "report", "extract_candidates"],
            "messages": [
                SystemMessage(content=prompt.render({"project_name": request.identity.project_id})),
                HumanMessage(content=json.dumps({"request": request.request, "constraints": task_constraints})),
            ],
            "summary": ConversationSummary(), "evidence": [], "selected_memory_ids": [],
            "prompt_references": {name: loaded.reference for name, loaded in self.foundation.prompts.items()},
            "model_configuration": self.foundation.model_configuration,
            "events": [HistoryEvent(
                event_id=request.request_id, identity=request.identity, run_id=request.run_id,
                sequence=1, kind="user", content=request.request,
            )],
            "observations": [], "successful_tools": [], "tool_rounds": 0,
        }
        graph = build_investigation_graph(self.foundation, self.adapter, diagnostics)
        return graph.invoke(state, {"recursion_limit": self.foundation.settings.max_tool_rounds * 3 + 5})


def prepare_runtime(settings: Settings, *, adapter: ChatAdapter) -> InvestigationRuntime:
    return InvestigationRuntime(foundation=prepare_foundation(settings), adapter=adapter)
