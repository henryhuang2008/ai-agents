"""Shared, bounded HTTP transport for public JSON APIs."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import time
from typing import Mapping

import requests


class ApiRequestError(RuntimeError):
    """Base class for failures while requesting a public API."""


class ApiConnectionError(ApiRequestError):
    """A connection to the API could not be established."""


class ApiTimeoutError(ApiRequestError):
    """The API request exceeded its configured timeout."""


class ApiHTTPError(ApiRequestError):
    """The API returned an unsuccessful HTTP status."""

    def __init__(self, status_code: int, message: str | None = None):
        self.status_code = status_code
        super().__init__(
            message or f"The weather provider returned HTTP {status_code}."
        )


class ApiRateLimitError(ApiHTTPError):
    """The API rate limit was reached."""

    def __init__(self):
        super().__init__(
            429, "The weather provider rate limit was reached; try again later."
        )


class ApiResponseError(ApiRequestError):
    """The API response was not valid JSON object data."""


class JsonApiClient:
    """A reusable requests session with bounded retries for safe GET requests."""

    _RETRYABLE_STATUSES = {408, 429, 500, 502, 503, 504}

    def __init__(
        self,
        *,
        connect_timeout: float = 5.0,
        read_timeout: float = 20.0,
        max_attempts: int = 3,
        max_retry_wait: float = 5.0,
        session: requests.Session | None = None,
    ) -> None:
        if connect_timeout <= 0 or read_timeout <= 0:
            raise ValueError("HTTP timeouts must be positive.")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least one.")
        if max_retry_wait <= 0:
            raise ValueError("max_retry_wait must be positive.")

        self._session = session if session is not None else requests.Session()
        self._session.headers.update(
            {
                "Accept": "application/json",
                "User-Agent": "weather-agent-starter/1.0",
            }
        )
        self._timeout = (connect_timeout, read_timeout)
        self._max_attempts = max_attempts
        self._max_retry_wait = max_retry_wait
        self._closed = False

    def get_json(
        self, endpoint: str, params: Mapping[str, object]
    ) -> dict[str, object]:
        if self._closed:
            raise RuntimeError("The HTTP client is closed.")

        for attempt in range(1, self._max_attempts + 1):
            try:
                response = self._session.get(
                    endpoint, params=params, timeout=self._timeout
                )
            except requests.exceptions.Timeout as exc:
                if attempt < self._max_attempts:
                    self._sleep(attempt)
                    continue
                raise ApiTimeoutError(
                    "The weather provider request timed out."
                ) from exc
            except requests.exceptions.ConnectionError as exc:
                if attempt < self._max_attempts:
                    self._sleep(attempt)
                    continue
                raise ApiConnectionError(
                    "Could not connect to the weather provider."
                ) from exc
            except requests.exceptions.RequestException as exc:
                raise ApiRequestError(
                    "The weather provider request failed."
                ) from exc

            if response.status_code in self._RETRYABLE_STATUSES:
                if attempt < self._max_attempts:
                    self._sleep(
                        attempt,
                        retry_after=response.headers.get("Retry-After"),
                    )
                    continue
                if response.status_code == 429:
                    raise ApiRateLimitError()
                raise ApiHTTPError(response.status_code)

            if not response.ok:
                raise ApiHTTPError(response.status_code)

            try:
                payload = response.json()
            except ValueError as exc:
                raise ApiResponseError(
                    "The weather provider returned invalid JSON."
                ) from exc
            if not isinstance(payload, dict):
                raise ApiResponseError(
                    "The weather provider returned an unexpected JSON structure."
                )
            return payload

        raise AssertionError("HTTP retry loop exited unexpectedly.")

    def _sleep(self, attempt: int, retry_after: str | None = None) -> None:
        delay = self._retry_after_seconds(retry_after)
        if delay is None:
            delay = 0.5 * (2 ** (attempt - 1))
        time.sleep(min(delay, self._max_retry_wait))

    @staticmethod
    def _retry_after_seconds(value: str | None) -> float | None:
        if value is None:
            return None
        try:
            return max(0.0, float(value))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                return None

    def close(self) -> None:
        if not self._closed:
            self._session.close()
            self._closed = True

    def __enter__(self) -> "JsonApiClient":
        if self._closed:
            raise RuntimeError("The HTTP client is closed.")
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()
