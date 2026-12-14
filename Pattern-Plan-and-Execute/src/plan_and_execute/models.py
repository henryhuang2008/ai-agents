"""Validated research plans, task actions, source evidence, and deliverables."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

type Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class ResearchRequest(Contract):
    goal: Text
    audience: str = "A small Python engineering team"
    constraints: list[str] = Field(default_factory=list)
    seed_urls: list[str] = Field(default_factory=list)
    as_of: str | None = None


class ResearchTask(Contract):
    task_id: Text
    objective: Text
    depends_on: list[str] = Field(default_factory=list)
    required_inputs: list[str] = Field(default_factory=list)
    source_expectations: str = "Use relevant retrieved evidence; label uncertainty."
    output_description: Text
    completion_criteria: Text
    deliverables: list[str] = Field(default_factory=list)


class ResearchPlan(Contract):
    revision: int = Field(default=1, ge=1)
    assumptions: list[str] = Field(default_factory=list)
    tasks: list[ResearchTask] = Field(min_length=1)
    required_deliverables: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_graph(self) -> Self:
        tasks = {task.task_id: task for task in self.tasks}
        if len(tasks) != len(self.tasks):
            raise ValueError("Task IDs must be unique")
        visited: set[str] = set()
        active: set[str] = set()

        def visit(task_id: str):
            if task_id not in tasks:
                raise ValueError("Unknown task dependency")
            if task_id in active:
                raise ValueError("Cyclic task dependencies")
            if task_id in visited:
                return
            active.add(task_id)
            for dependency in tasks[task_id].depends_on:
                visit(dependency)
            active.remove(task_id)
            visited.add(task_id)

        for task_id in tasks:
            visit(task_id)
        covered = {name for task in self.tasks for name in task.deliverables}
        if not set(self.required_deliverables) <= covered:
            raise ValueError("Every required deliverable must have a producing task")
        return self


class PlanningResult(Contract):
    plan: ResearchPlan | None = None
    clarification: str | None = None

    @model_validator(mode="after")
    def one_outcome(self) -> Self:
        if (self.plan is None) == (not self.clarification):
            raise ValueError("Provide a plan or a clarification, exclusively")
        return self


class SourceCandidate(Contract):
    url: str
    title: str
    snippet: str = ""


class SourceRecord(Contract):
    source_id: str
    requested_url: str
    url: str
    title: str
    publisher: str = "Unknown"
    published_at: str | None = None
    retrieved_at: str
    content_hash: str
    text: Text
    source_mode: Literal["fixture", "web"]


class EvidenceRecord(Contract):
    evidence_id: str
    source_id: str
    task_id: str
    excerpt: Text
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class Finding(Contract):
    text: Text
    evidence_ids: list[str] = Field(min_length=1)


class TaskResult(Contract):
    task_id: Text
    status: Literal["completed", "blocked"]
    summary: Text
    findings: list[Finding] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class TaskAction(Contract):
    """One discriminated operation; explicit fields work with JSON-only providers."""

    kind: Literal["search", "fetch", "extract", "submit"]
    query: str | None = None
    url: str | None = None
    source_id: str | None = None
    excerpt: str | None = None
    result: TaskResult | None = None

    @model_validator(mode="after")
    def check_arguments(self) -> Self:
        expected = {
            "search": {"query"},
            "fetch": {"url"},
            "extract": {"source_id", "excerpt"},
            "submit": {"result"},
        }[self.kind]
        supplied = {
            name
            for name in ("query", "url", "source_id", "excerpt", "result")
            if getattr(self, name) is not None
        }
        if self.kind == "extract" and supplied == {"source_id"} and self.source_id:
            return self
        if supplied != expected or any(getattr(self, name) == "" for name in expected):
            raise ValueError("Action arguments do not match its kind")
        return self


class ReviewDecision(Contract):
    decision: Literal["accept", "retry", "replan", "clarify", "stop"]
    reason: Text
    accept_current_result: bool = False
    supersede_task_ids: list[str] = Field(default_factory=list)


class ReplanningResult(Contract):
    plan: ResearchPlan
    reason: Text
    supersede_task_ids: list[str] = Field(default_factory=list)


class ResearchBrief(Contract):
    status: Literal["complete", "partial", "clarification"]
    title: Text
    summary: Text
    findings: list[Finding] = Field(default_factory=list)
    recommendation: str = ""
    recommendation_evidence_ids: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
