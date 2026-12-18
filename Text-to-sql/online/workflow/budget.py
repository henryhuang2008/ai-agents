"""Shared provider-attempt and end-to-end time budgets."""

from dataclasses import dataclass
from math import floor
from time import monotonic


class BudgetExceeded(RuntimeError):
    """The request exhausted its time or provider-attempt budget."""


@dataclass(frozen=True)
class RecoveryLimits:
    repairs: int = 1
    provider_requests: int = 7
    seconds: int = 30

    def __post_init__(self):
        if type(self.repairs) is not int or not 0 <= self.repairs <= 2:
            raise ValueError("Configure between zero and two repairs.")
        if (type(self.provider_requests) is not int or type(self.seconds) is not int
                or not 1 <= self.provider_requests <= 7 or not 1 <= self.seconds <= 30):
            raise ValueError("Keep provider attempts and time within pilot limits.")


@dataclass
class RequestBudget:
    deadline: float
    max_requests: int
    requests: int = 0
    chat_requests: int = 0
    embedding_requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_prompt_tokens: int = 0
    chat_usage_responses: int = 0
    embedding_tokens: int = 0
    embedding_usage_responses: int = 0

    def remaining(self) -> float:
        seconds = self.deadline - monotonic()
        if seconds <= 0:
            raise BudgetExceeded("The request deadline was reached.")
        return seconds

    def reserve(self, timeout: int, *, chat: bool = False) -> int:
        remaining = floor(self.remaining())
        if self.requests >= self.max_requests or remaining < 1:
            raise BudgetExceeded("The provider request or time budget was reached.")
        self.requests += 1
        if chat:
            self.chat_requests += 1
        else:
            self.embedding_requests += 1
        return min(remaining, timeout)

    def record_chat(self, response) -> None:
        usage = getattr(getattr(response, "raw", None), "usage", None)
        if usage is None or getattr(usage, "prompt_tokens", None) is None or getattr(usage, "completion_tokens", None) is None:
            return
        self.chat_usage_responses += 1
        self.prompt_tokens += usage.prompt_tokens
        self.completion_tokens += usage.completion_tokens
        self.cached_prompt_tokens += min(usage.prompt_tokens, getattr(usage, "prompt_cache_hit_tokens", 0) or 0)
