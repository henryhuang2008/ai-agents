from unittest.mock import Mock, call, patch

import pytest
import requests

from agent_app.clients.http import (
    ApiHTTPError,
    ApiRateLimitError,
    ApiResponseError,
    ApiTimeoutError,
    JsonApiClient,
)


def response(status: int, body: bytes, headers: dict[str, str] | None = None):
    result = requests.Response()
    result.status_code = status
    result._content = body
    result.headers.update(headers or {})
    return result


def make_client(session: Mock, **kwargs) -> JsonApiClient:
    return JsonApiClient(session=session, **kwargs)


def test_retries_timeout_and_transient_http_error_then_returns_json():
    session = Mock()
    session.headers = {}
    session.get.side_effect = [
        requests.Timeout(),
        response(503, b'{"error":"temporary"}'),
        response(200, b'{"results":[]}'),
    ]
    client = make_client(session, max_attempts=3)

    with patch("agent_app.clients.http.time.sleep") as sleep:
        result = client.get_json("https://example.test/data", {"q": "x"})

    assert result == {"results": []}
    assert session.get.call_count == 3
    assert session.get.call_args.kwargs["timeout"] == (5.0, 20.0)
    assert sleep.call_args_list == [call(0.5), call(1.0)]


def test_caps_retry_after_and_reports_rate_limit():
    session = Mock()
    session.headers = {}
    session.get.return_value = response(
        429, b'{"error":"limited"}', {"Retry-After": "30"}
    )
    client = make_client(session, max_attempts=2, max_retry_wait=2)

    with patch("agent_app.clients.http.time.sleep") as sleep:
        with pytest.raises(ApiRateLimitError):
            client.get_json("https://example.test/data", {})

    assert session.get.call_count == 2
    sleep.assert_called_once_with(2)


def test_does_not_retry_non_transient_http_errors():
    session = Mock()
    session.headers = {}
    session.get.return_value = response(400, b"{}")
    client = make_client(session, max_attempts=3)

    with pytest.raises(ApiHTTPError) as error:
        client.get_json("https://example.test/data", {})

    assert error.value.status_code == 400
    session.get.assert_called_once()


@pytest.mark.parametrize("body", [b"not-json", b"[]"])
def test_rejects_invalid_or_unexpected_json(body):
    session = Mock()
    session.headers = {}
    session.get.return_value = response(200, body)
    client = make_client(session)

    with pytest.raises(ApiResponseError):
        client.get_json("https://example.test/data", {})


def test_exhausted_timeout_is_distinct_and_session_closes():
    session = Mock()
    session.headers = {}
    session.get.side_effect = requests.Timeout()
    client = make_client(session, max_attempts=1)

    with pytest.raises(ApiTimeoutError):
        with client:
            client.get_json("https://example.test/data", {})

    session.close.assert_called_once()
