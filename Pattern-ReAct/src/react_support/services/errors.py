"""Application-owned service failures safe to expose as tool observations."""

from react_support.tools.schemas import ToolError


class ServiceError(RuntimeError):
    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.error = ToolError(code=code, message=message, retryable=retryable)
