import pytest
from pydantic import ValidationError

from hitl.app.config import Settings
from hitl.features.support.tools.orders import (
    OrderLookupFailure,
    load_orders,
    lookup_order,
)
from hitl.shared.deepseek.client import DeepSeekConfigurationError, DeepSeekRequestBudget, DeepSeekClient


def test_settings_have_safe_defaults_and_budget_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    settings = Settings(_env_file=None)
    assert settings.deepseek_model == "deepseek-chat"
    assert settings.deepseek_base_url == "https://api.deepseek.com"
    assert settings.deepseek_max_requests == 3
    assert settings.deepseek_max_tool_calls == 1
    assert settings.has_deepseek_credentials is False


def test_invalid_settings_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, DEEPSEEK_MAX_REQUESTS=0)


def test_mock_orders_cover_valid_unknown_and_failure_cases() -> None:
    orders = load_orders()
    assert lookup_order("ORDER-123", orders).status == "shipped"
    with pytest.raises(KeyError, match="Unknown order"):
        lookup_order("ORDER-UNKNOWN", orders)
    with pytest.raises(OrderLookupFailure, match="Simulated"):
        lookup_order("ORDER-FAIL", orders)


def test_request_budget_is_bounded() -> None:
    budget = DeepSeekRequestBudget(max_requests=1, max_tool_calls=1)
    budget.record_request()
    budget.record_tool_calls(1)
    with pytest.raises(RuntimeError, match="request budget"):
        budget.record_request()
    with pytest.raises(RuntimeError, match="tool-call budget"):
        budget.record_tool_calls(1)


def test_client_requires_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(DeepSeekConfigurationError, match="DEEPSEEK_API_KEY"):
        DeepSeekClient(Settings(_env_file=None))
