"""Checkpointable task contracts; no checkpointer is constructed in Stage 1."""

from typing import Annotated, Literal, TypedDict
from operator import add

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import PositiveInt, model_validator

from context_engineering.contracts import ArtifactReference, Contract, Identifier, PromptReference, SourceReference, TaskIdentity
from context_engineering.llm.contracts import ModelConfiguration
from context_engineering.history.models import HistoryEvent
from context_engineering.memory.models import IncidentReport, MemoryExtraction


class ConversationSummary(Contract):
    text: str = ""
    first_sequence: PositiveInt | None = None
    last_sequence: PositiveInt | None = None
    prompt: PromptReference | None = None

    @model_validator(mode="after")
    def validate_coverage(self) -> "ConversationSummary":
        has_coverage = self.first_sequence is not None or self.last_sequence is not None
        if has_coverage:
            if self.first_sequence is None or self.last_sequence is None:
                raise ValueError("summary coverage requires both sequence boundaries")
            if self.first_sequence > self.last_sequence:
                raise ValueError("summary coverage must be ordered")
            if not self.text.strip() or self.prompt is None:
                raise ValueError("covered summaries require text and a prompt reference")
        elif self.text.strip() or self.prompt is not None:
            raise ValueError("non-empty summaries require source coverage")
        return self


class InvestigationState(TypedDict, total=False):
    identity: TaskIdentity
    run_id: Identifier
    status: Literal["running", "waiting", "completed", "failed"]
    goal: str
    constraints: list[str]
    hypotheses: list[str]
    findings: list[str]
    completed_steps: list[str]
    pending_steps: list[str]
    messages: Annotated[list[AnyMessage], add_messages]
    summary: ConversationSummary
    evidence: list[SourceReference]
    selected_memory_ids: list[str]
    prompt_references: dict[str, PromptReference]
    model_configuration: ModelConfiguration
    events: Annotated[list[HistoryEvent], lambda old, new: merge_events(old, new)]
    observations: Annotated[list[dict], add]
    successful_tools: Annotated[list[str], add]
    tool_rounds: int
    report: IncidentReport | None
    extraction: MemoryExtraction | None
    artifacts: list[ArtifactReference]
    workflow_version: str
    saved_memory_ids: list[str]
    memory_revisions: dict[str, int]
    memory_enabled: bool
    open_questions: list[str]
    prompt_release_id: str | None


def merge_events(old, new):
    events = {event.event_id: event for event in old}
    for event in new:
        if event.event_id in events and events[event.event_id] != event:
            raise ValueError("history event changed during graph replay")
        events[event.event_id] = event
    return sorted(events.values(), key=lambda event: event.sequence)
