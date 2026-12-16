import json
from pathlib import Path

from support_assistant.tools.subscription import SyntheticTools


def test_lookup_is_scoped_to_user(tmp_path: Path) -> None:
    fixtures = tmp_path / "customers.json"
    fixtures.write_text(json.dumps([
        {"user_id": "user-a", "subscription": {"plan": "Pro", "status": "active"}},
        {"user_id": "user-b", "subscription": {"plan": "Starter", "status": "cancelled"}},
    ]), encoding="utf-8")
    tools = SyntheticTools(fixtures)
    assert tools.lookup_subscription("user-a")["subscription"]["plan"] == "Pro"
    assert tools.lookup_subscription("unknown")["ok"] is False


def test_ticket_creation_is_idempotent(tmp_path: Path) -> None:
    fixtures = tmp_path / "customers.json"
    fixtures.write_text("[]", encoding="utf-8")
    tools = SyntheticTools(fixtures)
    first = tools.create_ticket("user-a", "billing", "same-key")
    second = tools.create_ticket("user-a", "billing", "same-key")
    assert first["ticket"]["id"] == second["ticket"]["id"]
    assert second["duplicate"] is True
