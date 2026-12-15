"""Bounded provider retries with error messages that do not contain request bodies."""

import random
import time
from collections.abc import Callable
from typing import TypeVar

import httpx
import openai

T = TypeVar("T")


class ProviderError(RuntimeError):
    """A sanitized provider failure."""


class ProviderResponseError(ProviderError):
    """A provider response failed local structural validation."""


def request_with_retries(
    provider: str,
    operation: Callable[[], T],
    max_retries: int,
    *,
    sleep: Callable[[float], None] = time.sleep,
    metrics: dict[str, int] | None = None,
) -> T:
    for attempt in range(max_retries + 1):
        retry_after = None
        started = time.perf_counter()
        if metrics is not None:
            metrics["requests"] = metrics.get("requests", 0) + 1
            metrics["retries"] = metrics.get("retries", 0) + int(attempt > 0)
        try:
            return operation()
        except (httpx.HTTPStatusError, openai.APIStatusError) as exc:
            status = (
                exc.response.status_code
                if isinstance(exc, httpx.HTTPStatusError)
                else exc.status_code
            )
            transient = status in (408, 409, 429) or status >= 500
            reason = f"HTTP {status}"
            retry_after = exc.response.headers.get("retry-after")
        except (httpx.TimeoutException, httpx.NetworkError, openai.APIConnectionError):
            transient = True
            reason = "network timeout or connection failure"
        finally:
            if metrics is not None:
                elapsed_ms = round((time.perf_counter() - started) * 1000)
                metrics["request_ms"] = metrics.get("request_ms", 0) + elapsed_ms
        if not transient or attempt == max_retries:
            raise ProviderError(f"{provider} request failed ({reason})") from None
        delay = min(0.5 * 2**attempt + random.uniform(0, 0.25), 10)
        if retry_after:
            try:
                delay = min(max(float(retry_after), 0), 10)
            except ValueError:
                pass
        sleep(delay)
    raise AssertionError("Unreachable retry state")
