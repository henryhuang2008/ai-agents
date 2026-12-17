"""Bounded LangChain agent execution with validated structured results."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call
from langchain.agents.structured_output import ToolStrategy
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from pydantic import BaseModel

from multi_agent_supervisor.settings import Settings


class InvestigationError(RuntimeError):
    """A case could not produce a validated result within its execution limits."""


@dataclass
class CaseBudget:
    max_calls: int
    timeout_seconds: float
    calls: int = 0
    started_at: float = field(default_factory=monotonic)
    agent_calls: dict[str, int] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock, repr=False)

    def remaining_seconds(self) -> float:
        remaining = self.timeout_seconds - (monotonic() - self.started_at)
        if remaining <= 0:
            raise InvestigationError("The case deadline was exceeded.")
        return remaining

    def consume(self, agent_name: str, agent_limit: int) -> None:
        with self.lock:
            self.remaining_seconds()
            if self.calls >= self.max_calls:
                raise InvestigationError("The shared model-call budget was exhausted.")
            if self.agent_calls.get(agent_name, 0) >= agent_limit:
                raise InvestigationError(f"The {agent_name} agent reached its model-call limit.")
            self.calls += 1
            self.agent_calls[agent_name] = self.agent_calls.get(agent_name, 0) + 1


def invoke_agent[ResultT: BaseModel](
    *,
    name: str,
    model: BaseChatModel,
    tools: Sequence[BaseTool],
    schema: type[ResultT],
    system_prompt: str,
    message: str,
    budget: CaseBudget,
    settings: Settings,
    agent_limit: int,
) -> ResultT:
    """Use an output tool alongside business tools, with at most one schema repair."""
    repairs = 0

    def repair_output(error: Exception) -> str:
        nonlocal repairs
        if repairs >= 1:
            raise InvestigationError(
                "Structured output remained invalid after one repair."
            ) from error
        repairs += 1
        return "Correct the structured response to match its schema, using only retrieved evidence."

    @wrap_model_call
    def bounded_call(
        request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]
    ) -> ModelResponse:
        # The shared model disables SDK retries. Count every retry here against both budgets.
        for attempt in range(settings.max_retries + 1):
            budget.consume(name, agent_limit)
            timeout = min(settings.request_timeout, budget.remaining_seconds())
            try:
                response = handler(
                    request.override(model_settings={**request.model_settings, "timeout": timeout})
                )
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                transient = isinstance(status, int) and (status == 429 or 500 <= status < 600)
                if not transient or attempt == settings.max_retries:
                    raise
            else:
                budget.remaining_seconds()
                return response
        raise InvestigationError("Model retries were exhausted.")

    agent = create_agent(
        model,
        tools=tools,
        system_prompt=system_prompt,
        middleware=[bounded_call],
        response_format=ToolStrategy(schema, handle_errors=repair_output),
        name=name,
    )
    response = agent.invoke(
        {"messages": [{"role": "user", "content": message}]},
        config={"recursion_limit": agent_limit * 3 + 2},
    )
    return schema.model_validate(response.get("structured_response"))
