"""Synchronous text generation with explicit routing and one retry layer."""

import math
from collections.abc import Callable, Sequence
from time import perf_counter, sleep
from typing import Protocol

from react_support.config import ChatProvider, ConfigurationError, Settings
from react_support.llm.errors import GatewayError, normalize_provider_error
from react_support.llm.schemas import ChatMessage, ChatResult, LLMError


class ChatGateway(Protocol):
    """The agent depends on this interface, which test doubles can implement."""

    def generate(self, messages: Sequence[ChatMessage]) -> ChatResult: ...


class ProviderAdapter(ChatGateway, Protocol):
    provider: ChatProvider
    model: str


class LLMGateway:
    def __init__(
        self,
        adapter: ProviderAdapter,
        *,
        max_retries: int = 2,
        sleeper: Callable[[float], None] = sleep,
        timer: Callable[[], float] = perf_counter,
    ) -> None:
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be a nonnegative integer.")
        self._adapter = adapter
        self._max_retries = max_retries
        self._sleep = sleeper
        self._timer = timer

    def generate(self, messages: Sequence[ChatMessage]) -> ChatResult:
        """Return text or raise GatewayError after at most 1 + max_retries attempts."""
        if not messages or any(not isinstance(message, ChatMessage) for message in messages):
            raise GatewayError(
                LLMError(
                    code="invalid_request", message="Provide at least one validated chat message."
                ),
                provider=self._adapter.provider,
            )
        # Snapshot caller input so retries always send the same validated messages.
        history = tuple(messages)
        started = self._timer()
        for attempt in range(self._max_retries + 1):
            try:
                result = self._adapter.generate(history)
                if not isinstance(result, ChatResult) or result.provider != self._adapter.provider:
                    error = LLMError(
                        code="invalid_response",
                        message="The LLM adapter returned an invalid result.",
                    )
                    raise GatewayError(error)
                return ChatResult.model_validate(
                    {
                        **result.model_dump(),
                        "duration_ms": (self._timer() - started) * 1000,
                    }
                )
            except GatewayError as exc:
                error = exc.error
                retry_after = None
            except Exception as exc:
                error = normalize_provider_error(exc)
                retry_after = _retry_after(exc)
            if not error.retryable or attempt == self._max_retries:
                raise GatewayError(
                    error, provider=self._adapter.provider, attempts=attempt + 1
                ) from None
            # Respect the provider's numeric cooldown, bounded to sixty seconds.
            # SDK retries remain disabled; this is still the only network retry layer.
            backoff = float(2 ** min(attempt, 3))
            self._sleep(max(backoff, retry_after or 0))
        raise AssertionError("Unreachable retry state")


def _retry_after(exc: Exception) -> float | None:
    headers = getattr(getattr(exc, "response", None), "headers", None)
    if headers is None:
        return None
    for name, scale in (("retry-after-ms", 0.001), ("retry-after", 1.0)):
        value = headers.get(name)
        if value is not None:
            try:
                seconds = float(value) * scale
            except (TypeError, ValueError):
                continue
            if math.isfinite(seconds) and seconds >= 0:
                return min(seconds, 60.0)
    return None


def create_gateway(
    settings: Settings,
    *,
    client_factory: Callable[..., object] | None = None,
    sleeper: Callable[[float], None] = sleep,
    timer: Callable[[], float] = perf_counter,
) -> LLMGateway:
    """Construct only the configured provider; never load .env or issue a request.

    A client factory accepts the selected text client's construction keywords.
    Tests supply fake factories and synthetic settings instead of live credentials.
    """
    try:
        settings.validate_for_chat()
        if settings.llm_provider == "deepseek":
            from react_support.llm.providers.deepseek import create_adapter
        else:
            from react_support.llm.providers.openai import create_adapter

        adapter = create_adapter(settings, client_factory=client_factory)
    except ConfigurationError as exc:
        raise GatewayError(
            LLMError(code="configuration", message=str(exc)), provider=settings.llm_provider
        ) from None
    except Exception:
        raise GatewayError(
            LLMError(
                code="configuration",
                message="Could not initialize the selected LLM adapter. Check its configuration.",
            ),
            provider=settings.llm_provider,
        ) from None
    return LLMGateway(adapter, max_retries=settings.llm_max_retries, sleeper=sleeper, timer=timer)
