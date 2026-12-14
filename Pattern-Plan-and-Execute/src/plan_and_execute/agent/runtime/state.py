"""Explicit mutable run state; plans and output records remain immutable contracts."""

from dataclasses import dataclass, field
from typing import Any

from plan_and_execute.models import ResearchBrief, ResearchPlan, ResearchRequest, TaskResult
from plan_and_execute.tools.evidence import EvidenceStore


@dataclass
class RunState:
    request: ResearchRequest
    source_description: dict = field(default_factory=dict)
    plan: ResearchPlan | None = None
    results: dict[str, TaskResult] = field(default_factory=dict)
    attempt_results: list[TaskResult] = field(default_factory=list)
    task_statuses: dict[str, str] = field(default_factory=dict)
    current_task_id: str | None = None
    superseded: set[str] = field(default_factory=set)
    historical_results: list[dict] = field(default_factory=list)
    revisions: list[dict] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    store: EvidenceStore = field(default_factory=EvidenceStore)
    brief: ResearchBrief | None = None
    terminal_reason: str = "running"
    clarification: str | None = None

    def emit(self, kind: str, **details: Any):
        self.events.append({"sequence": len(self.events) + 1, "kind": kind, **details})

    def ready(self):
        if self.plan is None:
            return []
        completed = {
            key
            for key, value in self.results.items()
            if value.status == "completed" and key not in self.superseded
        }
        return [
            task
            for task in self.plan.tasks
            if task.task_id not in completed
            and task.task_id not in self.superseded
            and set(task.depends_on) <= completed
        ]

    def satisfied(self):
        if self.plan is None:
            return False
        completed = {
            key
            for key, value in self.results.items()
            if value.status == "completed" and key not in self.superseded
        }
        tasks = [task for task in self.plan.tasks if task.task_id not in self.superseded]
        deliverables = {
            item for task in tasks if task.task_id in completed for item in task.deliverables
        }
        return (
            all(task.task_id in completed for task in tasks)
            and set(self.plan.required_deliverables) <= deliverables
        )

    def compact_results(self):
        return {
            key: value.model_dump()
            for key, value in self.results.items()
            if key not in self.superseded and value.status == "completed"
        }
