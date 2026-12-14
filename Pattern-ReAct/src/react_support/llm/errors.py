"""Provider-independent failures without provider response bodies or credentials."""

from json import JSONDecodeError

import httpx
from pydantic import ValidationError

from react_support.config import ChatProvider
from react_support.llm.schemas import LLMError


class GatewayError(RuntimeError):
    """A safe public failure; raw provider exceptions are not attached as causes."""

    def __init__(
        self, error: LLMError, *, provider: ChatProvider | None = None, attempts: int = 0
    ) -> None:
        super().__init__(error.message)
        self.error = error
        self.provider = provider
        self.attempts = attempts


def normalize_provider_error(exc: Exception) -> LLMError:
    """Classify SDK/HTTP errors without importing optional provider SDKs.

    Only status codes, SDK class identities, and known machine-readable error codes
    are inspected. Provider messages, request headers, and bodies are never echoed.
    """
    status = getattr(exc, "status_code", None)
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
    if not isinstance(status, int) or isinstance(status, bool):
        status = None
    code = _error_code(exc)

    if status in {401, 403}:
        return LLMError(
            code="authentication",
            message="The selected LLM rejected authentication or access. Check its key and access.",
        )
    if status == 402:
        return LLMError(
            code="rate_limit",
            message="The LLM account has insufficient balance or quota. Check API billing.",
        )
    if status == 429:
        quota_exhausted = code in {"insufficient_quota", "billing_hard_limit_reached"}
        return LLMError(
            code="rate_limit",
            message="The LLM rate or quota limit was reached. Retry later or check account quota.",
            retryable=not quota_exhausted,
        )
    if (
        status == 408
        or isinstance(exc, (TimeoutError, httpx.TimeoutException))
        or _is_sdk_error(exc, "APITimeoutError")
    ):
        return LLMError(
            code="timeout", message="The selected LLM request timed out.", retryable=True
        )
    if code == "tool_use_failed":
        return LLMError(
            code="invalid_response",
            message=(
                "The model attempted native tools or returned an invalid tool response. "
                "Use a model that follows the text ReAct protocol."
            ),
        )
    if code in {
        "model_not_found",
        "invalid_model",
        "model_not_supported",
        "model_decommissioned",
        "model_not_available",
        "unsupported_model",
    }:
        return LLMError(
            code="invalid_model",
            message="The LLM model is unavailable or unsupported. Check the model setting.",
        )
    if status == 409 or isinstance(status, int) and 500 <= status <= 599:
        return LLMError(
            code="unavailable",
            message="The selected LLM service is temporarily unavailable.",
            retryable=True,
        )
    if isinstance(exc, httpx.TransportError) or _is_sdk_error(exc, "APIConnectionError"):
        return LLMError(
            code="unavailable",
            message="Could not connect to the selected LLM service.",
            retryable=True,
        )
    if isinstance(status, int) and 400 <= status <= 499:
        return LLMError(
            code="invalid_request",
            message="The selected LLM rejected the request. Check the model, endpoint, and inputs.",
        )
    if isinstance(exc, (JSONDecodeError, ValidationError)) or _is_sdk_error(
        exc, "APIResponseValidationError"
    ):
        return LLMError(
            code="invalid_response", message="The selected LLM returned an invalid response."
        )
    # Unexpected/programming errors must not cause repeated requests.
    return LLMError(
        code="unavailable",
        message="The LLM request could not be completed. Inspect the integration configuration.",
    )


def invalid_response(message: str) -> GatewayError:
    """Use only application-owned static messages, never provider response text."""
    return GatewayError(LLMError(code="invalid_response", message=message))


def _error_code(exc: Exception) -> str | None:
    code = getattr(exc, "code", None)
    if isinstance(code, str):
        return code.casefold()
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        error = body.get("error", body)
        if isinstance(error, dict) and isinstance(error.get("code"), str):
            return error["code"].casefold()
    return None


def _is_sdk_error(exc: Exception, name: str) -> bool:
    return any(
        base.__name__ == name and base.__module__.split(".")[0] == "openai"
        for base in type(exc).__mro__
    )
