import json
from pathlib import Path

import pytest

from app.models import ProposalError
from app.repository import connect, initialize
from app.support_agent import OfflineClient, generate


DATA = Path(__file__).resolve().parent.parent / "data"


class StaticClient:
    def __init__(self, response):
        self.response = response

    def complete(self, messages, tools):
        return self.response


def test_offline_agent_searches_and_cites(tmp_path):
    with connect(tmp_path / "test.db") as conn:
        initialize(conn, DATA)
        draft = generate(conn, "T-1001", OfflineClient())
        assert draft.article_ids == ["KB-01"]
        assert draft.reply_draft


@pytest.mark.parametrize("response", [
    {"content": "not json"},
    {"content": json.dumps({"priority": "urgent", "reply_draft": "Reply", "reason": "Reason", "article_ids": []})},
    {"content": json.dumps({"priority": "high", "reply_draft": "Reply", "reason": "Reason", "article_ids": ["KB-999"]})},
])
def test_bad_agent_output_is_rejected(tmp_path, response):
    with connect(tmp_path / "test.db") as conn:
        initialize(conn, DATA)
        with pytest.raises(ProposalError):
            generate(conn, "T-1001", StaticClient(response))


def test_tool_limit(tmp_path):
    response = {"tool_calls": [{"id": str(i), "function": {"name": "search_kb", "arguments": '{"query":"charge"}'}} for i in range(4)]}
    with connect(tmp_path / "test.db") as conn:
        initialize(conn, DATA)
        with pytest.raises(ProposalError, match="limit"):
            generate(conn, "T-1001", StaticClient(response))
