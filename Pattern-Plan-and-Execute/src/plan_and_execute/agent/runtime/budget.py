"""Shared admission control, including retries and a finalization reserve."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from plan_and_execute.config import Settings


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class RunBudget:
    settings: Settings
    clock: Callable[[], float] = time.monotonic
    model_calls: int = 0
    tool_calls: int = 0
    task_attempts: int = 0
    revisions: int = 0
    actions: dict[str, int] = field(default_factory=dict)
    deadline: float = field(init=False)

    def __post_init__(self):
        self.deadline = self.clock() + self.settings.agent_max_runtime_seconds

    def check(self, *, finalizing: bool = False):
        remaining = self.deadline - self.clock()
        reserve = 0 if finalizing else min(10, self.settings.agent_max_runtime_seconds / 10)
        if remaining <= reserve:
            raise BudgetExceeded("runtime_limit")

    def model(self, role: str):
        self.check(finalizing=role == "writer")
        limit = self.settings.agent_max_model_calls - (role != "writer")
        if self.model_calls >= limit:
            raise BudgetExceeded("model_call_limit")
        self.model_calls += 1

    def tool(self):
        self.check()
        if self.tool_calls >= self.settings.agent_max_tool_calls:
            raise BudgetExceeded("tool_call_limit")
        self.tool_calls += 1

    def task(self):
        self.check()
        if self.task_attempts >= self.settings.agent_max_tasks:
            raise BudgetExceeded("task_limit")
        self.task_attempts += 1

    def action(self, task_id: str):
        self.check()
        count = self.actions.get(task_id, 0)
        if count >= self.settings.agent_max_actions_per_task:
            raise BudgetExceeded("task_action_limit")
        self.actions[task_id] = count + 1

    def revise(self):
        self.check()
        if self.revisions >= self.settings.agent_max_plan_revisions:
            raise BudgetExceeded("revision_limit")
        self.revisions += 1

    def remaining(self, role: str = "executor") -> float:
        self.check(finalizing=role == "writer")
        reserve = 0 if role == "writer" else min(10, self.settings.agent_max_runtime_seconds / 10)
        return max(0.001, self.deadline - self.clock() - reserve)

    def counts(self):
        return {
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
            "task_attempts": self.task_attempts,
            "revisions": self.revisions,
            "actions": dict(self.actions),
        }
