class GatewayError(Exception):
    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


def provider_error(exc: Exception) -> GatewayError:
    """Never include provider exception text: it can contain request bodies or credentials."""
    status = getattr(exc, "status_code", None)
    kind = type(exc).__name__.lower()
    if status in (401, 403) or "authentication" in kind:
        return GatewayError(
            "provider_auth", "Model authentication failed. Check the configured provider key."
        )
    if status == 429 or "ratelimit" in kind:
        return GatewayError(
            "provider_rate_limit",
            "The model provider is rate-limiting requests. Try again later.",
            retryable=True,
        )
    if isinstance(exc, TimeoutError) or "timeout" in kind:
        return GatewayError(
            "provider_timeout",
            "The model request timed out. Try again or reduce the investigation scope.",
            retryable=True,
        )
    if status in (400, 404, 422):
        return GatewayError(
            "provider_request",
            "The model rejected this request. Check model capabilities and configuration.",
        )
    if (isinstance(status, int) and status >= 500) or "connection" in kind:
        return GatewayError(
            "provider_unavailable",
            "The model provider is unavailable. Try again later.",
            retryable=True,
        )
    return GatewayError(
        "provider_error", "The model request failed. Check the provider configuration and retry."
    )
