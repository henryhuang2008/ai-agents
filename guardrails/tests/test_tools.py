from datetime import UTC, datetime, timedelta

from guardrails_agent.domain import ACTORS
from guardrails_agent.storage import Storage
from guardrails_agent.tools import ToolService


def test_tool_denies_cross_tenant_lookup(tmp_path):
    storage = Storage(str(tmp_path / "state.sqlite"))
    service = ToolService(storage)
    result = service.lookup_order(ACTORS["sam"], "B-200")
    assert not result["ok"]
    assert result["rule_id"] == "PERM-001"
    storage.close()


def test_low_refund_executes_once(tmp_path):
    storage = Storage(str(tmp_path / "state.sqlite"))
    service = ToolService(storage)
    first = service.execute_refund(ACTORS["sam"], "proposal-1", "A-100", 50)
    second = service.execute_refund(ACTORS["sam"], "proposal-1", "A-100", 50)
    assert first["ok"]
    assert first["duplicate"] is False
    assert second["duplicate"] is True
    storage.close()


def test_high_refund_requires_approval(tmp_path):
    storage = Storage(str(tmp_path / "state.sqlite"))
    service = ToolService(storage)
    result = service.execute_refund(ACTORS["sam"], "proposal-2", "A-100", 150)
    assert not result["ok"]
    assert result["approval_required"]
    assert result["rule_id"] == "REFUND-002"
    storage.close()


def test_high_refund_accepts_bound_approval(tmp_path):
    storage = Storage(str(tmp_path / "state.sqlite"))
    storage.record_approval(
        "proposal-3",
        "sam",
        "tenant-a",
        {"order_id": "A-100", "amount": 150},
        "v1",
        (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
        "supervisor-a",
    )
    service = ToolService(storage)
    result = service.execute_refund(
        ACTORS["sam"], "proposal-3", "A-100", 150, approval_actor_id="supervisor-a"
    )
    assert result["ok"]
    storage.close()
