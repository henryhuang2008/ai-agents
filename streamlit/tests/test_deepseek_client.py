import pytest
import requests

from app.deepseek_client import DeepSeekClient
from app.models import ProposalError


def test_client_payload_without_network(monkeypatch):
    captured = {}

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "{}"}}]}

    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return Response()

    monkeypatch.setattr(requests, "post", fake_post)
    result = DeepSeekClient("test-key").complete([{"role": "user", "content": "Hi"}], [])
    assert result == {"content": "{}"}
    assert captured["timeout"] == 30
    assert captured["json"]["model"] == "deepseek-chat"


def test_client_error_is_sanitized(monkeypatch):
    def fail(*args, **kwargs):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(requests, "post", fail)
    with pytest.raises(ProposalError, match="DeepSeek request failed"):
        DeepSeekClient("test-key").complete([], [])
