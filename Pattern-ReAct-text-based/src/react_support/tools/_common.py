"""Wrap read-only operations in typed, safe observation envelopes."""

from collections.abc import Callable

from react_support.models.schemas import ContractModel
from react_support.services.errors import ServiceError
from react_support.tools.schemas import ToolError, ToolResult


def observe[T: ContractModel](operation: Callable[[], T]) -> ToolResult[T]:
    try:
        data = operation()
        if not isinstance(data, ContractModel):
            raise TypeError("A tool operation must return a validated data contract.")
        # Concrete parameterization preserves all nested domain fields in JSON.
        return ToolResult[type(data)].success(data)
    except ServiceError as exc:
        return ToolResult.failure(exc.error)
    except TimeoutError:
        return ToolResult.failure(
            ToolError(code="timeout", message="The tool request timed out.", retryable=True)
        )
    except Exception:
        return ToolResult.failure(
            ToolError(code="internal_error", message="The tool could not complete the request.")
        )
